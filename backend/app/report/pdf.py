"""In-memory PDF report: summary page, questions checklist, flagged issues and a clause appendix."""

import io
import os
import re
from datetime import datetime
from html import escape
from pathlib import Path
from threading import Lock
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    CondPageBreak, Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

FONT_LOCK = Lock()
WEIGHTS = {"high": 15, "medium": 7, "low": 2}

INK = colors.HexColor("#233d36")
MUTED = colors.HexColor("#64716c")
LINE = colors.HexColor("#dfe6df")
SOFT = colors.HexColor("#edf3ec")
ACCENT = colors.HexColor("#27664d")
SEVERITY = {
    "high": (colors.HexColor("#a14632"), colors.HexColor("#faeae4")),
    "medium": (colors.HexColor("#9a6815"), colors.HexColor("#fff1d7")),
    "low": (colors.HexColor("#32663f"), colors.HexColor("#eaf3e9")),
}

LABELS = {
    "en": {
        "title": "Contract review report", "tagline": "Unravel the fine print.", "private": "Private · informational only",
        "document": "Document", "type": "Contract type", "language": "Explanation language", "date": "Prepared on",
        "clauses": "Clauses reviewed", "mode": "Explanations", "ai_mode": "{n} of {total} AI-checked", "rules_mode": "Rules only",
        "score": "REVIEW SCORE", "start": "Start with these", "none": "No configured flags found. Read the original carefully.",
        "terms": "The details at a glance", "not_found": "Not found", "questions": "Questions to ask before signing",
        "questions_note": "Tick each one off once you have a clear answer in writing.",
        "issues": "Flagged issues", "issues_none": "No issues matched the configured rules. This does not mean the contract is safe.",
        "clause": "Clause", "page": "page", "evidence_none": "Document-wide check — this protection was not found anywhere.",
        "ask": "What to ask", "legal": "Legal context", "source": "Official source",
        "appendix": "Clause by clause", "why": "Why it was flagged", "original": "Original text", "plain": "In plain language",
        "about": "About this report", "high": "High", "medium": "Medium", "low": "Low",
        "rental": "Rental agreement", "freelance": "Freelance contract", "other": "Other",
        "en": "English", "hi": "Hindi",
        "about_score": "The score adds up detected flags: {formula}. Higher means more concerns. A low score does not establish safety.",
        "about_method": "Flags come from fixed, explainable screening rules. Where an AI explanation is shown, its quote was checked against the original text; verify the meaning yourself.",
        "about_legal": "Legal context entries are plain-language summaries for orientation, not the official text. Laws vary by state; check the official source.",
        "disclaimer": "This report provides plain-language information, not legal advice. For important decisions consult a qualified lawyer.",
        "footer": "ClauseLoom · Informational only, not legal advice",
        "page_of": "Page {n} of {total}",
        "warnings": "Notes about this document",
    },
    "hi": {
        "title": "अनुबंध समीक्षा रिपोर्ट", "tagline": "बारीक शर्तें, आसान भाषा में।", "private": "निजी · केवल जानकारी हेतु",
        "document": "दस्तावेज़", "type": "अनुबंध का प्रकार", "language": "व्याख्या की भाषा", "date": "तैयार करने की तारीख",
        "clauses": "जाँची गई शर्तें", "mode": "व्याख्याएँ", "ai_mode": "{total} में से {n} AI-जाँची", "rules_mode": "केवल नियम",
        "score": "समीक्षा अंक", "start": "इनसे शुरू करें", "none": "कोई तय चिंता नहीं मिली। फिर भी मूल पाठ ध्यान से पढ़ें।",
        "terms": "ज़रूरी बातें एक नज़र में", "not_found": "नहीं मिला", "questions": "हस्ताक्षर से पहले ये सवाल पूछें",
        "questions_note": "हर सवाल का लिखित और साफ़ जवाब मिलने पर उस पर निशान लगाएँ।",
        "issues": "चिह्नित मुद्दे", "issues_none": "तय नियमों से कोई मुद्दा मेल नहीं खाया। इसका मतलब यह नहीं कि अनुबंध सुरक्षित है।",
        "clause": "शर्त", "page": "पृष्ठ", "evidence_none": "पूरे दस्तावेज़ की जाँच — यह सुरक्षा कहीं नहीं मिली।",
        "ask": "क्या पूछें", "legal": "कानूनी संदर्भ", "source": "आधिकारिक स्रोत",
        "appendix": "हर शर्त विस्तार से", "why": "क्यों चिह्नित किया गया", "original": "मूल पाठ", "plain": "आसान भाषा में",
        "about": "इस रिपोर्ट के बारे में", "high": "अधिक", "medium": "मध्यम", "low": "कम",
        "rental": "किराये का अनुबंध", "freelance": "फ्रीलांस अनुबंध", "other": "अन्य",
        "en": "अंग्रेज़ी", "hi": "हिन्दी",
        "about_score": "अंक मिली चिंताओं को जोड़कर बनते हैं: {formula}। अधिक अंक यानी अधिक चिंताएँ। कम अंक सुरक्षा की गारंटी नहीं।",
        "about_method": "चिंताएँ तय और समझाए जा सकने वाले नियमों से मिलती हैं। जहाँ AI व्याख्या है, उसका उद्धरण मूल पाठ से जाँचा गया है; अर्थ खुद भी जाँचें।",
        "about_legal": "कानूनी संदर्भ आसान भाषा के सारांश हैं, आधिकारिक पाठ नहीं। कानून राज्य के अनुसार बदलते हैं; आधिकारिक स्रोत जाँचें।",
        "disclaimer": "यह रिपोर्ट समझने में सहायता के लिए है, कानूनी सलाह नहीं। महत्वपूर्ण फैसलों के लिए योग्य वकील से सलाह लें।",
        "footer": "ClauseLoom · केवल जानकारी हेतु, कानूनी सलाह नहीं",
        "page_of": "पृष्ठ {n} / {total}",
        "warnings": "इस दस्तावेज़ के बारे में",
    },
}
TERM_LABELS = {
    "en": {"rent": "Monthly rent", "fee": "Project fee", "deposit": "Security deposit", "duration": "Duration",
           "notice": "Notice period", "lock_in": "Lock-in", "payment": "Payment terms", "renewal": "Renewal",
           "jurisdiction": "Jurisdiction"},
    "hi": {"rent": "मासिक किराया", "fee": "प्रोजेक्ट शुल्क", "deposit": "सुरक्षा जमा", "duration": "अवधि",
           "notice": "सूचना अवधि", "lock_in": "लॉक-इन", "payment": "भुगतान की शर्तें", "renewal": "नवीनीकरण",
           "jurisdiction": "क्षेत्राधिकार"},
}


def _fonts():
    """Register regular/bold faces for Latin and Devanagari; fall back to Helvetica when none exist."""
    regular = os.getenv("REPORT_FONT", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf")
    bold = os.getenv("REPORT_FONT_BOLD", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")
    hindi = os.getenv("REPORT_HINDI_FONT", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf")
    hindi_bold = os.getenv("REPORT_HINDI_FONT_BOLD", "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf")
    faces = {"ClauseLoom": (regular, 0), "ClauseLoom-Bold": (bold, 0),
             "ClauseLoomHindi": (hindi, 0), "ClauseLoomHindi-Bold": (hindi_bold, 0)}
    nirmala = "C:/Windows/Fonts/Nirmala.ttc"
    if not Path(regular).exists() and Path(nirmala).exists():
        # Nirmala UI covers Latin and Devanagari; index 1 is its bold face.
        faces = {"ClauseLoom": (nirmala, 0), "ClauseLoom-Bold": (nirmala, 1),
                 "ClauseLoomHindi": (nirmala, 0), "ClauseLoomHindi-Bold": (nirmala, 1)}
    names = {}
    with FONT_LOCK:
        registered = pdfmetrics.getRegisteredFontNames()
        for name, (path, index) in faces.items():
            if Path(path).exists():
                if name not in registered:
                    pdfmetrics.registerFont(TTFont(name, path, subfontIndex=index))
                names[name] = name
    base = names.get("ClauseLoom", "Helvetica")
    return {
        "regular": base,
        "bold": names.get("ClauseLoom-Bold", base if base != "Helvetica" else "Helvetica-Bold"),
        "hindi": names.get("ClauseLoomHindi"),
        "hindi_bold": names.get("ClauseLoomHindi-Bold", names.get("ClauseLoomHindi")),
    }


class ScoreRing(Flowable):
    def __init__(self, score, color, caption, font, bold, size=104):
        super().__init__()
        self.score, self.color, self.caption, self.font, self.bold, self.size = score, color, caption, font, bold, size
        self.width = self.height = size

    def draw(self):
        c, s, w = self.canv, self.size, 9
        c.setLineWidth(w)
        c.setStrokeColor(SOFT)
        c.circle(s / 2, s / 2, s / 2 - w, stroke=1, fill=0)
        if self.score:
            c.setStrokeColor(self.color)
            c.setLineCap(1)
            c.arc(w, w, s - w, s - w, startAng=90, extent=-3.6 * max(2, self.score))
        c.setFillColor(INK)
        c.setFont(self.bold, 26)
        c.drawCentredString(s / 2, s / 2 - 2, str(self.score))
        c.setFillColor(MUTED)
        c.setFont(self.font, 7)
        c.drawCentredString(s / 2, s / 2 - 16, self.caption)


class CheckBox(Flowable):
    width = height = 9

    def draw(self):
        self.canv.setStrokeColor(ACCENT)
        self.canv.setLineWidth(0.9)
        self.canv.roundRect(0, -1, 9, 9, 1.5, stroke=1, fill=0)


def make_report(result: dict) -> bytes:
    fonts = _fonts()
    info = result.get("doc_info", {})
    lang = "hi" if info.get("lang") == "hi" else "en"
    L, terms_l = LABELS[lang], TERM_LABELS[lang]
    hindi_bold_names = {fonts["bold"]}

    def style(name, size=9.5, leading=None, font=None, color=INK, **kw):
        return ParagraphStyle(name, fontName=font or fonts["regular"], fontSize=size, leading=leading or size * 1.55,
                              textColor=color, shaping=True, **kw)

    S = {
        "body": style("body"),
        "muted": style("muted", 8.5, color=MUTED),
        "small": style("small", 8, color=MUTED),
        "h1": style("h1", 17, 23, fonts["bold"], spaceBefore=4, spaceAfter=10),
        "h2": style("h2", 12.5, 17, fonts["bold"]),
        "h3": style("h3", 10.5, 14, fonts["bold"]),
        "label": style("label", 7.5, 10, fonts["bold"], color=MUTED),
        "value": style("value", 9.5, 13, fonts["bold"]),
        "verdict": style("verdict", 15, 20, fonts["bold"]),
        "quote": style("quote", 8.8, 13.5, color=colors.HexColor("#4c4426")),
        "ask": style("ask", 9.3, 14, fonts["bold"], color=ACCENT),
        "ref": style("ref", 8.2, 12, color=colors.HexColor("#3d5a4f")),
        "original": style("original", 8.6, 13, color=colors.HexColor("#3a4a44")),
        "pill": style("pill", 7.5, 10, fonts["bold"], alignment=TA_CENTER),
    }

    def p(value, st="body", color=None):
        """Paragraph with escaped text; Devanagari runs use the Hindi face when the base font lacks it."""
        stl = S[st] if isinstance(st, str) else st
        content = escape(str(value)).replace("\n", "<br/>")
        if fonts["hindi"] and fonts["hindi"] != fonts["regular"]:
            face = fonts["hindi_bold"] if stl.fontName in hindi_bold_names else fonts["hindi"]
            content = re.sub(r"[\u0900-\u097f]+(?:[\s\u0900-\u097f]*[\u0900-\u097f])?",
                             lambda m: f'<font name="{face}">{m[0]}</font>', content)
        if color is not None:
            content = f'<font color="{color.hexval()}">{content}</font>'
        return Paragraph(content, stl)

    def pill(level, width=52):
        fg, bg = SEVERITY[level]
        t = Table([[p(L[level], "pill", fg)]], colWidths=[width])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("ROUNDEDCORNERS", [3, 3, 3, 3]),
                               ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                               ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
        return t

    def box(rows, widths, background=None, border=LINE, padding=10, extra=()):
        t = Table(rows, colWidths=widths)
        cmds = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), padding),
                ("RIGHTPADDING", (0, 0), (-1, -1), padding), ("TOPPADDING", (0, 0), (-1, -1), padding * 0.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), padding * 0.8)]
        if border is not None:
            cmds += [("BOX", (0, 0), (-1, -1), 0.7, border), ("ROUNDEDCORNERS", [6, 6, 6, 6])]
        if background is not None:
            cmds.append(("BACKGROUND", (0, 0), (-1, -1), background))
        t.setStyle(TableStyle(cmds + list(extra)))
        return t

    def section(title, note=None):
        items = [Spacer(1, 16), p(title, "h2")]
        if note:
            items += [Spacer(1, 3), p(note, "muted")]
        return [CondPageBreak(90), *items, Spacer(1, 9)]

    def clip(text, limit=420):
        text = re.sub(r"\s+", " ", text or "").strip()
        return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"

    page_w, page_h = A4
    margin = 42
    frame_w = page_w - 2 * margin
    summary = result["summary"]
    clauses = result["clauses"]
    score_level = "high" if summary["overall_score"] > 55 else "medium" if summary["overall_score"] > 25 else "low"
    grounded = sum(1 for c in clauses if c.get("ai_available"))
    story = [Spacer(1, 8), p(L["title"], "h1")]

    # Document facts.
    facts = [
        (L["document"], info.get("filename") or "—"),
        (L["type"], L.get(info.get("doc_type", "other"), info.get("doc_type", "—"))),
        (L["language"], L[lang]),
        (L["date"], datetime.now().strftime("%d %b %Y")),
        (L["clauses"], str(len(clauses))),
        (L["mode"], L["ai_mode"].format(n=grounded, total=len(clauses)) if grounded else L["rules_mode"]),
    ]
    cells = [[p(k.upper(), "label"), p(v, "value")] for k, v in facts]
    grid = [[cells[i], cells[i + 1], cells[i + 2]] for i in (0, 3)]
    story.append(box(grid, [frame_w / 3] * 3, border=LINE, padding=9,
                     extra=[("LINEBELOW", (0, 0), (-1, 0), 0.5, LINE), ("LINEAFTER", (0, 0), (1, -1), 0.5, LINE)]))
    story.append(Spacer(1, 14))

    # Score and verdict.
    fg, _ = SEVERITY[score_level]
    counts = Table([[pill(level, 58), p(str(summary["counts"][level]), "value")] for level in ("high", "medium", "low")],
                   colWidths=[64, 30])
    counts.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    top = [p(L["start"], "h3"), Spacer(1, 5)]
    for flag in summary["top_flags"] or []:
        top += [p(f"{flag['category']}", "value", SEVERITY[flag["severity"]][0]),
                p(flag["explanation_template"], "muted"), Spacer(1, 4)]
    if not summary["top_flags"]:
        top.append(p(L["none"], "muted"))
    verdict = [p(summary["label"], "verdict", fg), Spacer(1, 4), p(summary["verdict"], "muted"), Spacer(1, 8), counts]
    story.append(box([[ScoreRing(summary["overall_score"], fg, L["score"], fonts["regular"], fonts["bold"]), verdict, top]],
                     [126, frame_w - 126 - 190, 190], padding=12,
                     extra=[("LINEBEFORE", (2, 0), (2, 0), 0.5, LINE), ("VALIGN", (0, 0), (0, 0), "MIDDLE")]))

    for warning in info.get("warnings", []):
        story += [Spacer(1, 8), box([[p(warning, "muted")]], [frame_w], background=colors.HexColor("#fff8e9"),
                                    border=colors.HexColor("#e2caa0"), padding=8)]

    # Key terms.
    if result.get("key_terms"):
        story += section(L["terms"])
        entries = list(result["key_terms"].items())
        rows = []
        for i in range(0, len(entries), 2):
            row = []
            for key, value in entries[i:i + 2]:
                row += [p(terms_l.get(key, key.replace("_", " ").title()), "muted"),
                        p(clip(value, 160), "value") if value else p(L["not_found"], "muted")]
            rows.append(row + [""] * (4 - len(row)))
        story.append(box(rows, [88, frame_w / 2 - 88] * 2, padding=8,
                         extra=[("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE), ("LINEAFTER", (1, 0), (1, -1), 0.5, LINE)]))

    flags = [(f, c["clause"]) for c in clauses for f in c["flags"]]
    flags.sort(key=lambda fc: (-WEIGHTS[fc[0]["severity"]], fc[1]["index"]))

    # Questions checklist (deduplicated, highest severity first).
    seen, questions = set(), []
    for flag, _clause in flags:
        if flag["suggestion_template"] not in seen:
            seen.add(flag["suggestion_template"])
            questions.append(flag)
    if questions:
        story += section(L["questions"], L["questions_note"])
        rows = [[CheckBox(), p(f["suggestion_template"]), pill(f["severity"], 50)] for f in questions]
        t = Table(rows, colWidths=[18, frame_w - 18 - 58, 58])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINE),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                               ("LEFTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (0, -1), 9.5)]))
        story.append(t)

    # Flagged issues as cards with a severity bar.
    story += section(L["issues"])
    if not flags:
        story.append(p(L["issues_none"], "muted"))
    inner_w = frame_w - 4 - 24
    for flag, clause in flags:
        fg, bg = SEVERITY[flag["severity"]]
        head = Table([[pill(flag["severity"]), p(flag["category"], "h3"),
                       p(f"{L['clause']} {clause['index']} · {L['page']} {clause['page']}", "small")]],
                     colWidths=[58, inner_w - 58 - 110, 110])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                  ("ALIGN", (2, 0), (2, 0), "RIGHT"), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        body = [head, Spacer(1, 7)]
        if flag["matched_text"]:
            body.append(box([[p("“" + clip(flag["matched_text"]) + "”", "quote")]], [inner_w], background=colors.HexColor("#fbf6e9"),
                            border=None, padding=7, extra=[("LINEBEFORE", (0, 0), (0, -1), 2, colors.HexColor("#d9b58c"))]))
        else:
            body.append(p(L["evidence_none"], "small"))
        body += [Spacer(1, 6), p(flag["explanation_template"]), Spacer(1, 6),
                 box([[p(L["ask"].upper(), "label", ACCENT)], [p(flag["suggestion_template"], "ask")]], [inner_w],
                     background=SOFT, border=None, padding=7)]
        for ref in flag.get("references", []):
            summary_text = ref["summary_hi"] if lang == "hi" and ref.get("summary_hi") else ref["summary"]
            applies = ref["applies_hi"] if lang == "hi" and ref.get("applies_hi") else ref["applies"]
            body += [Spacer(1, 6), p(f"{L['legal'].upper()} · {ref['source']}, {ref['provision']}", "label"),
                     p(summary_text + (f" ({applies})" if applies else ""), "ref"),
                     Paragraph(f'<link href="{escape(ref["url"])}" color="{ACCENT.hexval()}"><u>{escape(L["source"])}</u></link>',
                               S["ref"])]
        card = Table([["", body]], colWidths=[4, frame_w - 4])
        card.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), fg), ("BOX", (0, 0), (-1, -1), 0.7, LINE),
                                  ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (1, 0), (1, 0), 12),
                                  ("RIGHTPADDING", (1, 0), (1, 0), 12), ("TOPPADDING", (1, 0), (1, 0), 10),
                                  ("BOTTOMPADDING", (1, 0), (1, 0), 11), ("LEFTPADDING", (0, 0), (0, 0), 0),
                                  ("RIGHTPADDING", (0, 0), (0, 0), 0)]))
        story += [card, Spacer(1, 9)]

    # Clause appendix.
    story += section(L["appendix"])
    for item in clauses:
        clause, level = item["clause"], item["explanation"]["risk_level"]
        head = Table([[p(f"{clause['index']:02d}", "value", MUTED), p(clause["heading"] or f"{L['clause']} {clause['index']}", "h3"),
                       pill(level)]], colWidths=[24, frame_w - 24 - 58, 58])
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                  ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("LINEABOVE", (0, 0), (-1, 0), 0.5, LINE),
                                  ("TOPPADDING", (0, 0), (-1, -1), 8)]))
        explanation = item["explanation"]
        text = clause["text"].strip()
        heading = (clause["heading"] or "").strip()
        if heading and text.startswith(heading):
            text = text[len(heading):].strip() or text  # the heading is already shown above
        story += [CondPageBreak(70), head, Spacer(1, 4), p(L["original"].upper(), "label"), p(text, "original")]
        if item.get("ai_available"):
            story += [Spacer(1, 4), p(L["plain"].upper(), "label"), p(explanation["plain_summary"], "body")]
            if explanation.get("why_it_matters") and explanation["why_it_matters"] != explanation["plain_summary"]:
                story.append(p(explanation["why_it_matters"], "muted"))
        elif item["flags"]:
            # Rules-only: show what the rules found instead of an "AI unavailable" placeholder.
            story += [Spacer(1, 4), p(L["why"].upper(), "label")]
            story += [p("• " + f["explanation_template"], "muted") for f in item["flags"]]
        story.append(Spacer(1, 10))

    # About.
    about = [p(L["about"], "h3"), Spacer(1, 4), p(L["about_score"].format(formula=summary["formula"]), "muted"),
             p(L["about_method"], "muted")]
    if any(f.get("references") for f, _ in flags):
        about.append(p(L["about_legal"], "muted"))
    about += [Spacer(1, 4), p(L["disclaimer"], "value")]
    story += [Spacer(1, 10), KeepTogether(box([[about]], [frame_w], background=SOFT, border=None, padding=12))]

    footer_font = fonts["hindi"] if lang == "hi" and fonts["hindi"] else fonts["regular"]
    title_text = f"ClauseLoom — {L['title']}"

    class NumberedCanvas(pdfcanvas.Canvas):
        """Two-pass canvas so every footer can say 'Page X of Y'."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total):
            n = self._pageNumber
            if n == 1:
                self.setFillColor(ACCENT)
                self.rect(0, page_h - 64, page_w, 64, stroke=0, fill=1)
                self.setFillColor(colors.white)
                self.setFont(fonts["bold"], 19)
                self.drawString(margin, page_h - 38, "clause")
                self.setFont(fonts["regular"], 19)
                self.drawString(margin + self.stringWidth("clause", fonts["bold"], 19), page_h - 38, "loom")
                self.setFont(footer_font, 8.5)
                self.drawString(margin, page_h - 53, L["tagline"])
                self.drawRightString(page_w - margin, page_h - 34, L["private"])
                self.drawRightString(page_w - margin, page_h - 48, datetime.now().strftime("%d %b %Y"))
            else:
                self.setFillColor(MUTED)
                self.setFont(fonts["bold"], 8)
                self.drawString(margin, page_h - 28, "clauseloom")
                self.setFont(fonts["regular"], 8)
                self.drawRightString(page_w - margin, page_h - 28, clip(info.get("filename") or "", 70))
                self.setStrokeColor(LINE)
                self.setLineWidth(0.6)
                self.line(margin, page_h - 34, page_w - margin, page_h - 34)
            self.setStrokeColor(LINE)
            self.setLineWidth(0.6)
            self.line(margin, 34, page_w - margin, 34)
            self.setFillColor(MUTED)
            self.setFont(footer_font, 7.5)
            self.drawString(margin, 22, L["footer"])
            self.drawRightString(page_w - margin, 22, L["page_of"].format(n=n, total=total))

    output = io.BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, title=title_text, author="ClauseLoom", leftMargin=margin,
                            rightMargin=margin, topMargin=78, bottomMargin=52)
    doc.build(story, canvasmaker=NumberedCanvas)
    return output.getvalue()
