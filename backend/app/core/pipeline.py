import asyncio
import hashlib
import re
from .extract import extract
from .segment import segment
from .redact import redact
from .doctype import detect
from .scoring import score, WEIGHTS
from ..rules.engine import detect_flags, key_terms, missing_protections
from ..rules.references import references_for
from ..llm.client import model
from ..config import settings
from ..models import Clause, Flag


class NotExplainable(Exception):
    """The clause exists but may not be sent to the model (scope rules)."""


async def explain_on_request(session, clause_id):
    """Explain one clause when the user asks. Returns the updated clause result, or None if the model failed.

    Raises KeyError for an unknown clause and NotExplainable when scope rules forbid sending it.
    """
    item = next((c for c in session.result.get("clauses", []) if c["clause"]["id"] == clause_id), None)
    if item is None:
        raise KeyError(clause_id)
    if item["ai_available"]:
        return item
    if not item.get("ai_requestable"):
        raise NotExplainable(clause_id)
    info = session.result["doc_info"]
    kind, lang = info["doc_type"], info["lang"]
    clause = Clause(**item["clause"])
    flags = [Flag(**{name: f[name] for name in Flag.model_fields}) for f in item["flags"]]
    key = cache_key(clause.text, lang, kind)
    ai = session.cache.get(key)
    if not ai:
        await model.available()
        ai = await model.explain(clause, flags, kind, lang)
    if session.deleted:
        raise KeyError(clause_id)
    if not ai:
        return None
    session.cache[key] = ai
    explanation = {**ai, "risk_level": item["explanation"]["risk_level"]}  # severity always comes from the rules
    item.update(explanation=explanation, confidence="grounded", ai_available=True, ai_requestable=False)
    session.emit("clause_result", item)
    return item


NOTES = {
    "failed": (
        "AI explanation unavailable for this clause. Review the original text alongside the rule findings.",
        "इस शर्त के लिए AI व्याख्या उपलब्ध नहीं है। मूल पाठ और नियमों से मिली जानकारी पढ़ें।",
    ),
    "not_sent": (
        "No screening rule flagged this clause, so it was not sent for an AI explanation. Read it yourself.",
        "किसी नियम ने इस शर्त को चिह्नित नहीं किया, इसलिए इसे AI व्याख्या के लिए नहीं भेजा गया। इसे खुद पढ़ें।",
    ),
    "on_demand": (
        "The rules found something to check here. Use “Explain this clause” for a plain-language explanation.",
        "नियमों को यहाँ जाँचने लायक बात मिली। आसान व्याख्या के लिए “यह शर्त समझाएँ” दबाएँ।",
    ),
}


def eligible(flags, boilerplate):
    """Whether a clause may be sent to the model at all (scope rules apply in every explain mode)."""
    return not boilerplate and (settings.explain_scope == "all" or bool(flags))


def cache_key(text, lang, kind):
    return hashlib.sha256((text + lang + kind).encode()).hexdigest()


def fallback(clause, flags, lang, note="failed"):
    risk = max((f.severity for f in flags), key=lambda k: WEIGHTS[k], default="low")
    summary = NOTES[note][0 if lang == "en" else 1]
    return {
        "plain_summary": summary,
        "who_benefits": "unclear",
        "risk_level": risk,
        "why_it_matters": flags[0].explanation_template
        if flags
        else (
            "No configured rule matched. This does not establish that the clause is safe."
            if lang == "en"
            else "कोई निर्धारित नियम नहीं मिला। इसका मतलब यह नहीं कि शर्त सुरक्षित है।"
        ),
        "what_to_ask_or_negotiate": flags[0].suggestion_template
        if flags
        else (
            "Ask for clarification of any unclear obligation." if lang == "en" else "किसी अस्पष्ट ज़िम्मेदारी के बारे में स्पष्टीकरण माँगें।"
        ),
        "evidence_quote": flags[0].matched_text if flags else "",
    }


async def analyze(session, data, filename, requested_type, lang, redact_pii):
    workers = []
    try:
        session.emit("status", {"stage": "extracting"})
        text, pages, warnings = await asyncio.to_thread(extract, data, filename)
        del data
        if session.deleted:
            return
        if redact_pii:
            text = redact(text)
            warnings.append("Pattern redaction is best-effort; names in prose and other identifiers may remain.")
        kind = detect(text) if requested_type == "auto" else requested_type
        await model.available()
        # In "flagged" scope only flagged clauses may leave the server, so no document excerpt is sent to classify it.
        if kind == "other" and requested_type == "auto" and settings.explain_scope == "all":
            kind = await model.classify(text)
        if kind == "other":
            warnings.append("This does not clearly look like a rental or freelance contract. Specialized rules are not applied.")
        session.emit("status", {"stage": "segmenting"})
        clauses = segment(text)
        info = {
            "filename": filename,
            "doc_type": kind,
            "pages": pages,
            "clause_count": len(clauses),
            "warnings": warnings,
            "model": settings.model_name,
            "lang": lang,
            "redacted": redact_pii,
            "jurisdiction": settings.jurisdiction,
            "ttl_minutes": settings.ttl // 60,
        }
        session.result = {"doc_info": info, "clauses": [], "key_terms": {}, "summary": None}
        session.emit("doc_info", info)
        if not model.loaded:
            session.emit(
                "status",
                {
                    "stage": "analyzing",
                    "notice": "Local model unavailable. Deterministic screening will continue; AI explanations are marked unavailable.",
                },
            )
        completed = 0

        async def one(clause):
            nonlocal completed
            flags = detect_flags(clause.text, kind, text, settings.jurisdiction)
            if clause.index == 1:
                flags += missing_protections(text, kind)
            key = cache_key(clause.text, lang, kind)
            boilerplate = bool(re.match(r"(?i)^(?:\d+[.)]?\s*)?(?:signatures?|definitions?)\b", clause.text)) and not flags
            send = eligible(flags, boilerplate)
            auto = send and settings.explain_mode == "auto"
            ai = session.cache.get(key)
            if not ai and auto:
                ai = await model.explain(clause, flags, kind, lang)
                if ai:
                    session.cache[key] = ai
            if session.deleted:
                return
            note = "on_demand" if send and not auto else "failed" if send or boilerplate else "not_sent"
            explanation = ai or fallback(clause, flags, lang, note)
            explanation["risk_level"] = max((f.severity for f in flags), key=lambda k: WEIGHTS[k], default="low")
            result = {
                "clause": clause.model_dump(),
                # References are attached after the model call so they never enter the prompt.
                "flags": [
                    {**f.model_dump(), "references": references_for(f.flag_id, kind, settings.jurisdiction)}
                    for f in flags
                ],
                "explanation": explanation,
                "confidence": "grounded" if ai else "rule-only",
                "ai_available": bool(ai),
                # The user may ask for an explanation: on demand, or to retry one that failed during analysis.
                "ai_requestable": send and not ai,
                "boilerplate": boilerplate,
            }
            session.result["clauses"].append(result)
            session.emit("clause_result", result)
            completed += 1
            session.emit("status", {"stage": "analyzing", "completed": completed, "total": len(clauses)})

        workers = [asyncio.create_task(one(c)) for c in clauses]
        await asyncio.gather(*workers)
        if session.deleted:
            return
        session.emit("status", {"stage": "summarizing"})
        session.result["clauses"].sort(key=lambda r: r["clause"]["index"])
        session.result["key_terms"] = key_terms(text)
        relevant = {
            "rental": {"rent", "deposit", "duration", "notice", "lock_in", "renewal", "jurisdiction"},
            "freelance": {"fee", "duration", "notice", "payment", "renewal", "jurisdiction"},
        }.get(kind, set())

        async def fill_term(field):
            # Term lookup sends keyword-matched excerpts, so it only runs when every clause may be sent.
            if not session.result["key_terms"][field] and settings.explain_scope == "all":
                value = await model.extract_term(field, clauses)
                if not session.deleted:
                    session.result["key_terms"][field] = value

        await asyncio.gather(*(fill_term(field) for field in relevant))
        if session.deleted:
            return
        session.result["summary"] = score(session.result["clauses"], lang)
        session.emit("key_terms", session.result["key_terms"])
        session.emit("summary", session.result["summary"])
        session.done = True
        session.emit("done", {"session_id": session.id})
    except asyncio.CancelledError:
        for worker in workers:
            worker.cancel()
        await asyncio.gather(*workers, return_exceptions=True)
        raise
    except Exception as error:
        session.done = True
        session.emit(
            "error",
            {"message": str(error) if isinstance(error, ValueError) else "Analysis could not finish. Please try another file."},
        )
