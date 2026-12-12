"""Synthetic prescription OCR verification tests for ocr/extractor.py."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# Allow running directly via `python tests/test_ocr.py` as well as `pytest`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ocr.extractor import extract_from_bytes, extract_from_file


def _load_font(size: int = 32) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    """Load a crisp sans-serif font on Windows/Linux with Pillow fallback."""
    for font_name in ("arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(font_name, size=size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def create_synthetic_prescription_image(output_path: Path) -> Path:
    """Generate a clean synthetic prescription PNG (non-PHI) using Pillow."""
    width, height = 1100, 620
    image = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(image)

    header_font = _load_font(40)
    body_font = _load_font(32)

    lines = [
        ("Rx  PRESCRIPTION SAMPLE", 60, 45, header_font),
        ("1. Tab. Amoxicillin 500mg - 1 tab twice daily for 5 days", 60, 150, body_font),
        ("2. Tab. Paracetamol 650mg - 1 tab as needed for fever", 60, 240, body_font),
        ("3. Tab. Metformin 500mg - 1 tab once daily after meal", 60, 330, body_font),
        ("Follow up with your doctor or pharmacist for confirmation", 60, 450, body_font),
    ]
    for text, x, y, font in lines:
        draw.text((x, y), text, fill=(20, 20, 20), font=font)

    image.save(output_path, format="PNG")
    return output_path


def test_extract_synthetic_prescription_image_and_cleanup() -> None:
    """Verify OCR output schema, extracted tokens, confidence scores, and PHI deletion."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        img_path = Path(tmp_dir) / "synthetic_rx.png"
        create_synthetic_prescription_image(img_path)

        results = extract_from_file(img_path, delete_after=True)

        # Core Rule 3: uploaded file must be deleted when delete_after=True.
        assert not img_path.exists(), "Prescription file was not deleted after OCR!"

    assert isinstance(results, list) and len(results) > 0, "Expected non-empty OCR results."

    # Verify JSON serializability and exact schema {text, confidence, bbox}.
    serialized = json.dumps(results, indent=2)
    assert serialized

    for item in results:
        assert set(item.keys()) == {"text", "confidence", "bbox"}
        assert isinstance(item["text"], str) and item["text"].strip()
        assert isinstance(item["confidence"], float)
        assert 0.0 <= item["confidence"] <= 1.0
        assert isinstance(item["bbox"], list) and len(item["bbox"]) == 4
        for point in item["bbox"]:
            assert isinstance(point, list) and len(point) == 2
            assert all(isinstance(coord, int) for coord in point)

    combined_text = " ".join(item["text"] for item in results).lower()
    for expected_token in ("amoxicillin", "paracetamol", "metformin", "500mg", "650mg"):
        assert expected_token in combined_text, (
            f"Expected '{expected_token}' in OCR output, got: {combined_text}"
        )

    print("\n=== CAREBRIDGE AI Synthetic Prescription OCR Results ===")
    for idx, item in enumerate(results, start=1):
        print(f"{idx:02d}. text={item['text']!r:20s} confidence={item['confidence']:.4f} bbox={item['bbox']}")


def test_extract_synthetic_prescription_pdf() -> None:
    """Verify PDF upload conversion via pdf2image and OCR extraction."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        png_path = Path(tmp_dir) / "synthetic_rx.png"
        pdf_path = Path(tmp_dir) / "synthetic_rx.pdf"
        create_synthetic_prescription_image(png_path)
        Image.open(png_path).convert("RGB").save(pdf_path, format="PDF", resolution=200.0)
        pdf_bytes = pdf_path.read_bytes()

    results = extract_from_bytes(pdf_bytes, "synthetic_rx.pdf")
    assert len(results) > 0
    combined_text = " ".join(item["text"] for item in results).lower()
    assert "amoxicillin" in combined_text
    assert "metformin" in combined_text


if __name__ == "__main__":
    test_extract_synthetic_prescription_image_and_cleanup()
    test_extract_synthetic_prescription_pdf()
    print("\nAll OCR verification checks passed.")
