import pypdfium2 as pdfium
from app.report.pdf import make_report


def flag(severity, category, quote, refs=()):
    return {"flag_id": category.lower(), "severity": severity, "category": category, "matched_text": quote,
            "explanation_template": f"{category} may be one-sided.", "suggestion_template": f"Can the {category} be capped?",
            "references": [{"id": r, "source": "Indian Contract Act, 1872", "provision": "Section 74", "summary": "Reasonable compensation.",
                            "summary_hi": "उचित मुआवज़ा।", "applies": "", "applies_hi": "", "url": "https://www.indiacode.nic.in/"}
                           for r in refs]}


def result(lang):
    clauses = []
    for i in range(1, 13):
        flags = [flag("high", "Penalty", "A penalty of two months' rent applies.", ["ica_s74"])] if i % 3 == 0 else []
        clauses.append({
            "clause": {"id": f"c{i}", "index": i, "heading": f"{i}. HEADING", "text": f"{i}. HEADING\n" + "Clause text. " * 40,
                       "page": 1 + i // 6},
            "flags": flags, "confidence": "rule-only", "ai_available": i % 2 == 0,
            "explanation": {"plain_summary": "Plain summary.", "why_it_matters": "Why.", "risk_level": "high" if flags else "low"},
        })
    return {
        "doc_info": {"filename": "agreement.pdf", "doc_type": "rental", "lang": lang, "warnings": ["Scanned page used OCR."]},
        "key_terms": {"rent": "Monthly rent is INR 20,000", "deposit": None},
        "clauses": clauses,
        "summary": {"overall_score": 60, "label": "Risky", "verdict": "Review.", "counts": {"high": 4, "medium": 0, "low": 0},
                    "formula": "min(100, 4 × 15)", "top_flags": [clauses[2]["flags"][0]]},
    }


def text_of(pdf: bytes):
    doc = pdfium.PdfDocument(pdf)
    return len(doc), " ".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))


def test_report_sections_and_page_numbers():
    pages, text = text_of(make_report(result("en")))
    assert pages >= 2
    for expected in ["Contract review report", "Questions to ask before signing", "Flagged issues", "Clause by clause",
                     "Legal context", f"Page 1 of {pages}", f"Page {pages} of {pages}", "Monthly rent", "Not found"]:
        assert expected in text, expected
    # The clause heading is printed once in the appendix, not repeated inside the original text.
    assert text.count("3. HEADING") == 1


def test_hindi_report_uses_hindi_labels():
    pages, text = text_of(make_report(result("hi")))
    assert pages >= 2
    assert "Contract review report" not in text
    assert f"/ {pages}" in text
