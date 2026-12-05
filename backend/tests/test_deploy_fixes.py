"""Fixes found by running the production image under Render free-plan limits (0.1 CPU, 512 MB)."""

import asyncio
import io
import httpx
import pytest
from PIL import Image
from app.config import settings
from app.core import ocr
from app.core.extract import extract
from app.llm import client as llm
from test_core import pdf_bytes


def test_large_photos_are_shrunk_before_ocr(monkeypatch):
    seen = {}

    def fake_ocr(image, lang, timeout, output_type):
        seen.update(size=image.size, timeout=timeout)
        return {"text": ["Rent"], "conf": ["90"]}

    monkeypatch.setattr(ocr.pytesseract, "image_to_data", fake_ocr)
    monkeypatch.setattr(settings, "ocr_max_side", 2200)
    monkeypatch.setattr(settings, "ocr_timeout", 180)
    photo = Image.new("L", (4000, 3000), "white")  # a 12 MP phone photo
    assert ocr.recognize(photo)[0] == "Rent"
    assert max(seen["size"]) == 2200 and seen["size"][0] / seen["size"][1] == pytest.approx(4 / 3, rel=0.01)
    assert seen["timeout"] == 180
    assert photo.size == (4000, 3000)  # the caller's image is not modified


def test_ocr_keeps_lines_and_paragraphs():
    # Found with a photographed agreement: the whole page came back as one clause because line breaks were lost.
    data = {
        "text": ["1.", "TERM", "", "The", "term", "is", "11", "months.", "2.", "DEPOSIT", "The", "deposit", "is", "INR", "60,000."],
        "conf": ["95"] * 15,
        "block_num": [1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2],
        "par_num": [1] * 15,
        "line_num": [1, 1, 1, 2, 2, 2, 2, 2, 1, 1, 2, 2, 2, 2, 2],
    }
    assert ocr._layout_text(data) == "1. TERM\nThe term is 11 months.\n\n2. DEPOSIT\nThe deposit is INR 60,000."
    assert ocr._layout_text({"text": ["a", "", "b"], "conf": ["90", "-1", "90"]}) == "a b"  # older output shape


def test_scanned_page_cap(monkeypatch):
    monkeypatch.setattr("app.core.extract.recognize", lambda im: ("Tenant pays rent.", False))
    monkeypatch.setattr(settings, "ocr_max_pages", 2)
    page = Image.new("RGB", (300, 300), "white")
    assert "rent" in extract(pdf_bytes(image=page, pages=2), "scan.pdf")[0]
    with pytest.raises(ValueError, match="more than 2 scanned pages"):
        extract(pdf_bytes(image=page, pages=3), "scan.pdf")
    # Text pages never count towards the cap.
    assert "Rent" in extract(pdf_bytes(text="Rent is INR 20,000 payable monthly by the tenant.", pages=5), "text.pdf")[0]


def test_failed_availability_is_retried_quickly(monkeypatch):
    # Found in the container: the first check ran before networking was up and was cached for five minutes.
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("network not ready")
        return httpx.Response(200, json={"data": []})

    monkeypatch.setenv("HOSTED_LLM_API_KEY", "test-key-not-real")
    monkeypatch.setattr(settings, "llm_enabled", True)
    model = llm.HostedOpenAIModel()
    model._transport = httpx.MockTransport(handler)
    assert asyncio.run(model.available()) is False
    assert asyncio.run(model.available()) is False and len(calls) == 1  # cached briefly
    model._checked -= model.RETRY_SECONDS + 1
    assert asyncio.run(model.available()) is True and len(calls) == 2
    assert model.inference_ready  # /api/health reports the model as available
    model._checked -= model.RETRY_SECONDS + 1
    assert asyncio.run(model.available()) is True and len(calls) == 2  # success is cached for longer


def test_png_upload_uses_recognize(monkeypatch):
    monkeypatch.setattr("app.core.extract.recognize", lambda im: ("Lock-in is 12 months.", False))
    data = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(data, format="PNG")
    assert "Lock-in" in extract(data.getvalue(), "photo.png")[0]
