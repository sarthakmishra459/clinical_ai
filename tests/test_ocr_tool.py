from __future__ import annotations

from PIL import Image

from app.tools import ocr_tool


def test_ocr_tool_handles_tesseract_failure(monkeypatch) -> None:
    class FakeTesseract:
        @staticmethod
        def image_to_data(*args, **kwargs):
            raise RuntimeError("missing binary")

    monkeypatch.setitem(__import__("sys").modules, "pytesseract", FakeTesseract)
    text, confidence = ocr_tool.ocr_image(Image.new("RGB", (10, 10)))
    assert text == ""
    assert confidence == 0.0
