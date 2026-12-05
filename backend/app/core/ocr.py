import os
import pytesseract
from PIL import Image
from ..config import settings

# Tesseract's OpenMP threads stall under container CPU quotas: at 0.1 CPU one page took >400 s multi-threaded
# and 15.5 s single-threaded (measured). The Tesseract subprocess inherits this unless the deployment sets it.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")


def recognize(image: Image.Image) -> tuple[str, bool]:
    # OCR time grows with pixel count; phone photos are often 12 MP. Shrinking the longest side to
    # OCR_MAX_SIDE keeps A4 text legible (~250 dpi) and makes slow CPUs (e.g. free hosting) practical.
    if max(image.size) > settings.ocr_max_side:
        image = image.copy()
        image.thumbnail((settings.ocr_max_side, settings.ocr_max_side))
    data = pytesseract.image_to_data(
        image, lang="eng+hin", timeout=settings.ocr_timeout, output_type=pytesseract.Output.DICT
    )
    confidence = [float(c) for c, w in zip(data["conf"], data["text"]) if w.strip() and float(c) >= 0]
    return _layout_text(data), not confidence or sum(confidence) / len(confidence) < 65


def _layout_text(data) -> str:
    """Rebuild lines and paragraphs from Tesseract's word table.

    Joining every word with spaces lost all line breaks, so clause segmentation saw a photo as one clause.
    Words are grouped by Tesseract's (block, paragraph, line) numbers; paragraphs are separated by a blank line.
    """
    keys = ("block_num", "par_num", "line_num")
    if not all(k in data for k in keys):
        return " ".join(w for w in data["text"] if w.strip())
    paragraphs, lines, current_par, current_line, words = [], [], None, None, []
    for i, word in enumerate(data["text"]):
        if not word.strip():
            continue
        par = (data["block_num"][i], data["par_num"][i])
        line = par + (data["line_num"][i],)
        if line != current_line and words:
            lines.append(" ".join(words))
            words = []
        if par != current_par and lines:
            paragraphs.append("\n".join(lines))
            lines = []
        current_par, current_line = par, line
        words.append(word.strip())
    if words:
        lines.append(" ".join(words))
    if lines:
        paragraphs.append("\n".join(lines))
    return "\n\n".join(paragraphs)
