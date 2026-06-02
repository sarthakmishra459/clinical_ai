from __future__ import annotations

from PIL import Image
import pytesseract
pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)

def tesseract_available() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def ocr_image(image: Image.Image, timeout_seconds: int = 8) -> tuple[str, float]:
    """Run Tesseract OCR and return text plus a coarse confidence estimate."""
    try:
        import pytesseract

        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, timeout=timeout_seconds)
        words = [w for w in data.get("text", []) if w.strip()]
        confidences = []
        for raw in data.get("conf", []):
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            if value >= 0:
                confidences.append(value)
        confidence = (sum(confidences) / len(confidences) / 100) if confidences else 0.45
        return " ".join(words), max(0.0, min(confidence, 1.0))
    except Exception:
        return "", 0.0
