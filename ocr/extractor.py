"""OCR extraction module for CAREBRIDGE AI.

Supports JPG, PNG, and PDF prescription inputs using OpenCV preprocessing,
pdf2image PDF rasterization, and EasyOCR recognition with per-token confidence
scores. Designed to process files in memory and delete temporary uploads when
requested so no PHI is retained.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import easyocr
import numpy as np
from pdf2image import convert_from_bytes

SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png"})
SUPPORTED_PDF_EXTENSIONS: frozenset[str] = frozenset({".pdf"})
SUPPORTED_EXTENSIONS: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS | SUPPORTED_PDF_EXTENSIONS


def _to_grayscale(image: np.ndarray) -> np.ndarray:
    """Extract Red channel for color images (sharpens blue ink) or pass 2D grayscale through."""
    if image.ndim == 2:
        return image
    if image.ndim == 3 and image.shape[2] >= 3:
        _, _, red_channel = cv2.split(image)[:3]
        return red_channel
    raise ValueError(f"Unsupported image shape for grayscale/red-channel conversion: {image.shape}")


def _enhance_contrast(gray: np.ndarray) -> np.ndarray:
    """Apply CLAHE local contrast enhancement to improve faded ink readability."""
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(gray)


def _denoise_image(gray: np.ndarray) -> np.ndarray:
    """Fast edge-preserving denoising for phone camera prescription images."""
    return cv2.bilateralFilter(gray, d=5, sigmaColor=25, sigmaSpace=25)


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small page tilt (in degrees) from dilated horizontal text lines.

    Positive return values indicate a counter-clockwise correction angle suitable
    for ``cv2.getRotationMatrix2D``. Returns 0.0 when no reliable tilt is detected.
    """
    _, binary_inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Connect characters horizontally so skew is measured along text lines rather than
    # the outer page bounding box.
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (30, 1))
    dilated = cv2.dilate(binary_inv, kernel, iterations=1)

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    angles: list[float] = []
    for contour in contours:
        if cv2.contourArea(contour) < 150:
            continue
        (_, _), (width, height), raw_angle = cv2.minAreaRect(contour)
        long_side = max(width, height)
        short_side = max(1.0, min(width, height))
        if long_side < 50 or (long_side / short_side) < 2.5:
            continue

        correction = raw_angle + 90.0 if width < height else raw_angle
        if correction > 45.0:
            correction -= 90.0
        elif correction < -45.0:
            correction += 90.0

        if abs(correction) <= 15.0:
            angles.append(correction)

    if not angles:
        return 0.0
    return float(np.median(angles))


def _deskew_image(gray: np.ndarray) -> np.ndarray:
    """Rotate image to correct small tilt angles while ignoring noise/negligible skew."""
    angle = _estimate_skew_angle(gray)
    if abs(angle) < 0.5:
        return gray

    height, width = gray.shape[:2]
    center = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(
        gray,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _resize_for_ocr(image: np.ndarray, max_width: int = 1024, min_dim: int = 500) -> np.ndarray:
    """Downscale any image wider than 1024px (preserving aspect ratio) for fast CPU OCR."""
    height, width = image.shape[:2]
    if width > max_width:
        scale = max_width / float(width)
        return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    longest = max(height, width)
    if longest < min_dim:
        scale = min_dim / float(max(1, longest))
        return cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return image


def preprocess_image(image: np.ndarray, *, apply_deskew: bool = True) -> np.ndarray:
    """Run OpenCV preprocessing: downscale >1024px, Red-channel extraction, CLAHE, deskew."""
    resized = _resize_for_ocr(image)
    red_gray = _to_grayscale(resized)
    contrasted = _enhance_contrast(red_gray)
    if apply_deskew:
        return _deskew_image(contrasted)
    return contrasted


def pdf_bytes_to_images(
    pdf_bytes: bytes,
    *,
    dpi: int = 200,
    poppler_path: str | None = None,
) -> list[np.ndarray]:
    """Rasterize PDF bytes into OpenCV BGR images in memory without persisting files."""
    if not pdf_bytes:
        raise ValueError("PDF input is empty.")

    # Prefer pdf2image when Poppler is available, with PyMuPDF fallback so PDFs
    # always work even if Poppler is missing from PATH.
    try:
        resolved_poppler = poppler_path if poppler_path is not None else (os.getenv("POPPLER_PATH") or None)
        pil_pages = convert_from_bytes(pdf_bytes, dpi=dpi, poppler_path=resolved_poppler)
        if pil_pages:
            return [cv2.cvtColor(np.array(page.convert("RGB")), cv2.COLOR_RGB2BGR) for page in pil_pages]
    except Exception:
        pass

    import pymupdf

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        if len(doc) == 0:
            raise ValueError("PDF contains no renderable pages.")
        images: list[np.ndarray] = []
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            if pix.n == 4:
                images.append(cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR))
            elif pix.n == 3:
                images.append(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))
            else:
                images.append(cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR))
        return images


def load_images_from_bytes(
    file_bytes: bytes,
    filename: str,
    *,
    dpi: int = 300,
    poppler_path: str | None = None,
) -> list[np.ndarray]:
    """Decode JPG, PNG, or PDF bytes into a list of OpenCV BGR page images."""
    if not file_bytes:
        raise ValueError("Uploaded file is empty.")

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(f"Unsupported file format '{ext or '<none>'}'. Supported: {supported}")

    if ext in SUPPORTED_PDF_EXTENSIONS:
        return pdf_bytes_to_images(file_bytes, dpi=dpi, poppler_path=poppler_path)

    buffer = np.frombuffer(file_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if decoded is None:
        raise ValueError(f"Unable to decode image file '{filename}'.")
    return [decoded]


@lru_cache(maxsize=4)
def get_reader(languages: tuple[str, ...] = ("en",), gpu: bool = False) -> easyocr.Reader:
    """Return a cached EasyOCR Reader instance."""
    return easyocr.Reader(list(languages), gpu=gpu)


def warmup_ocr() -> easyocr.Reader:
    """Preload the EasyOCR English reader singleton at server startup."""
    return get_reader(("en",), gpu=False)


def _format_detection(raw_bbox: Any, text: str, confidence: float) -> dict[str, Any]:
    """Normalize an EasyOCR detection tuple into a JSON-serializable dictionary."""
    clean_bbox = [[int(round(float(pt[0]))), int(round(float(pt[1])))] for pt in raw_bbox]
    return {
        "text": str(text).strip(),
        "confidence": round(float(confidence), 4),
        "bbox": clean_bbox,
    }


def _sort_reading_order(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order OCR detections top-to-bottom into line rows, then left-to-right."""
    if not items:
        return []

    def _metrics(item: dict[str, Any]) -> tuple[float, float, float]:
        ys = [pt[1] for pt in item["bbox"]]
        xs = [pt[0] for pt in item["bbox"]]
        y_center = (min(ys) + max(ys)) / 2.0
        height = max(1.0, float(max(ys) - min(ys)))
        x_left = float(min(xs))
        return y_center, height, x_left

    annotated = sorted(((*_metrics(it), it) for it in items), key=lambda row: row[0])

    rows: list[list[tuple[float, float, float, dict[str, Any]]]] = []
    for entry in annotated:
        y_center, height, _, _ = entry
        if not rows:
            rows.append([entry])
            continue
        current_row = rows[-1]
        row_y = sum(r[0] for r in current_row) / len(current_row)
        row_h = min(r[1] for r in current_row)
        tolerance = max(15.0, 0.35 * min(height, row_h))
        if abs(y_center - row_y) <= tolerance:
            current_row.append(entry)
        else:
            rows.append([entry])

    ordered: list[dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda entry: entry[2])
        ordered.extend(entry[3] for entry in row)
    return ordered


def extract_from_bytes(
    file_bytes: bytes,
    filename: str,
    *,
    languages: tuple[str, ...] = ("en",),
    gpu: bool = False,
    width_ths: float = 0.5,
    ycenter_ths: float = 0.4,
    apply_deskew: bool = True,
    dpi: int = 300,
    poppler_path: str | None = None,
) -> list[dict[str, Any]]:
    """Extract OCR text tokens, confidence scores, and bounding boxes from bytes.

    Args:
        file_bytes: Raw JPG, PNG, or PDF bytes.
        filename: Original filename (used to detect file extension).
        languages: EasyOCR language codes.
        gpu: Whether to run EasyOCR on GPU.
        width_ths: Horizontal merge threshold for EasyOCR word boxes. Lower values
            preserve per-word confidence scores instead of merging entire lines.
        apply_deskew: Whether to run skew correction during OpenCV preprocessing.
        dpi: Rasterization DPI for PDF pages.
        poppler_path: Optional Poppler ``bin/`` path for ``pdf2image`` on Windows.

    Returns:
        List of ``{"text": str, "confidence": float, "bbox": [[x, y], ...]}`` dicts.
    """
    pages = load_images_from_bytes(
        file_bytes,
        filename,
        dpi=dpi,
        poppler_path=poppler_path,
    )
    reader = get_reader(languages=languages, gpu=gpu)

    results: list[dict[str, Any]] = []
    for page_img in pages:
        processed = preprocess_image(page_img, apply_deskew=apply_deskew)
        raw_detections = reader.readtext(
            processed,
            detail=1,
            paragraph=False,
            batch_size=8,
            min_size=10,
            width_ths=width_ths,
            ycenter_ths=ycenter_ths,
            canvas_size=1600,
        )
        page_items = [
            _format_detection(bbox, text, conf)
            for bbox, text, conf in raw_detections
            if str(text).strip()
        ]
        results.extend(_sort_reading_order(page_items))

    return results


def extract_from_file(
    file_path: str | Path,
    *,
    delete_after: bool = False,
    languages: tuple[str, ...] = ("en",),
    gpu: bool = False,
    width_ths: float = 0.5,
    ycenter_ths: float = 0.4,
    apply_deskew: bool = True,
    dpi: int = 300,
    poppler_path: str | None = None,
) -> list[dict[str, Any]]:
    """Extract OCR tokens from a file on disk, optionally deleting it afterward.

    When ``delete_after=True``, the source file is removed unconditionally in a
    ``finally`` block to enforce CAREBRIDGE AI's zero-PHI storage rule.
    """
    path = Path(file_path)
    try:
        if not path.is_file():
            raise FileNotFoundError(f"Prescription file not found: {path}")
        file_bytes = path.read_bytes()
        return extract_from_bytes(
            file_bytes,
            path.name,
            languages=languages,
            gpu=gpu,
            width_ths=width_ths,
            ycenter_ths=ycenter_ths,
            apply_deskew=apply_deskew,
            dpi=dpi,
            poppler_path=poppler_path,
        )
    finally:
        if delete_after and path.exists():
            path.unlink(missing_ok=True)
