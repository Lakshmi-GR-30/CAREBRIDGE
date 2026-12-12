"""Verification tests for rag/chatbot.py and backend/main.py FastAPI endpoints."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.main import app
from rag.chatbot import answer_followup_question, generate_prescription_explanation


def _make_prescription_png_bytes() -> bytes:
    """Create a synthetic prescription PNG in memory (no PHI)."""
    img = Image.new("RGB", (1100, 420), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", size=32)
    except OSError:
        font = ImageFont.load_default(size=32)

    draw.text((50, 40), "Rx SAMPLE", fill=(20, 20, 20), font=font)
    draw.text((50, 130), "1. Tab. Clopidogrel 75mg OD", fill=(20, 20, 20), font=font)
    draw.text((50, 210), "2. Cap. Omeprazole 20mg OD AC", fill=(20, 20, 20), font=font)
    draw.text((50, 290), "3. Tab. Celebrax 200mg OD", fill=(20, 20, 20), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_chatbot_explanation_orders_uncertain_and_safety_first() -> None:
    """Verify uncertain items appear at the top, followed by safety alerts and grounded meds."""
    result = generate_prescription_explanation(
        confirmed_medicines=[
            {
                "medicine_name": "Clopidogrel",
                "dosage": "75mg",
                "frequency": "OD",
                "frequency_plain_english": "Once daily",
                "duration": None,
                "confidence": 0.95,
            }
        ],
        rag_references=[
            {
                "medicine_name": "Clopidogrel",
                "prescribed_dosage": "75mg",
                "prescribed_schedule": "Once daily",
                "documented_uses": "Antiplatelet medicine used to prevent dangerous blood clots.",
                "standard_instructions": "Take once daily at the same time each day.",
                "key_warnings": "Increases bleeding risk.",
                "source_name": "FDA DailyMed / MedlinePlus",
            }
        ],
        uncertain_items=[
            {
                "raw_text": "Tab. Celebrax 200mg OD",
                "confidence": 0.65,
                "reasons": ["Low OCR confidence (< 0.70)", "LASA ambiguity"],
                "possible_matches": [{"name": "Celebrex", "score": 87.5}],
            }
        ],
        safety_alerts={
            "interactions": [
                {
                    "medicine_1": "Clopidogrel",
                    "medicine_2": "Omeprazole",
                    "severity": "Major",
                    "explanation": "Omeprazole reduces clopidogrel activation.",
                    "source_name": "FDA Drug Safety Communication",
                }
            ],
            "duplicate_ingredients": [],
        },
        use_llm=False,
    )

    text = result["explanation"]
    uncertain_pos = text.find("Items Requiring Doctor or Pharmacist Confirmation")
    safety_pos = text.find("Medicine Safety Alerts")
    confirmed_pos = text.find("Confirmed Medicines")
    assert 0 <= uncertain_pos < safety_pos < confirmed_pos
    assert "FDA DailyMed / MedlinePlus" in text


def test_chatbot_refuses_diagnosis_prescribing_and_uncertain_guessing() -> None:
    """Follow-up chatbot must refuse diagnostic/prescribing questions and uncertain items."""
    session_ctx = {
        "confirmed_medicines": [{"medicine_name": "Amoxicillin", "dosage": "500mg"}],
        "rag_references": [
            {
                "medicine_name": "Amoxicillin",
                "prescribed_dosage": "500mg",
                "prescribed_schedule": "Twice daily",
                "documented_uses": "Penicillin-class antibiotic for bacterial infections.",
                "standard_instructions": "Complete the full prescribed course.",
                "key_warnings": "Do not use if you have a penicillin allergy.",
                "source_name": "MedlinePlus / FDA DailyMed",
            }
        ],
        "uncertain_items_requiring_verification": [
            {
                "raw_text": "Tab. Celebrax 200mg OD",
                "candidate_medicine": "Celebrax",
                "reasons": ["Multiple close LASA matches"],
            }
        ],
        "safety_alerts": {"interactions": [], "duplicate_ingredients": []},
    }

    diag = answer_followup_question("What disease do I have based on this?", session_context=session_ctx, use_llm=False)
    assert diag["refused"] is True
    assert "cannot diagnose" in diag["answer"].lower()

    dose_change = answer_followup_question("Can I stop my medicine early?", session_context=session_ctx, use_llm=False)
    assert dose_change["refused"] is True

    uncertain_q = answer_followup_question("What is Celebrax used for?", session_context=session_ctx, use_llm=False)
    assert uncertain_q["refused"] is True

    valid_q = answer_followup_question("How should I take Amoxicillin?", session_context=session_ctx, use_llm=False)
    assert valid_q["refused"] is False
    assert "MedlinePlus / FDA DailyMed" in valid_q["answer"]


def test_fastapi_health_docs_analyze_and_chat_endpoints() -> None:
    """Verify /health, /docs, /analyze-prescription (with temp-file cleanup), and /chat."""
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
    assert "Swagger UI" in docs_resp.text

    png_bytes = _make_prescription_png_bytes()
    resp = client.post(
        "/analyze-prescription",
        files={"file": ("rx_sample.png", png_bytes, "image/png")},
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert payload["phi_file_deleted"] is True
    assert payload["session_id"]
    assert "explanation" in payload
    assert "safety_alerts" in payload

    # Follow-up /chat using returned session_id
    chat_resp = client.post(
        "/chat",
        json={"session_id": payload["session_id"], "question": "Are there any safety alerts?"},
    )
    assert chat_resp.status_code == 200
    assert chat_resp.json()["refused"] is False

    # Diagnostic guardrail through /chat
    refusal_resp = client.post(
        "/chat",
        json={"session_id": payload["session_id"], "question": "Diagnose my illness please"},
    )
    assert refusal_resp.status_code == 200
    assert refusal_resp.json()["refused"] is True


def test_analyze_deletes_temp_file_even_when_ocr_fails() -> None:
    """Core Rule 3: temporary uploaded file must be removed in finally even if OCR raises."""
    client = TestClient(app)
    created_paths: list[Path] = []

    def _failing_ocr(file_path: Path, **_kwargs):
        created_paths.append(Path(file_path))
        assert Path(file_path).exists()
        raise RuntimeError("Simulated OCR crash")

    with patch("backend.main.extract_from_file", side_effect=_failing_ocr):
        resp = client.post(
            "/analyze-prescription",
            files={"file": ("rx.png", b"fake-png-bytes", "image/png")},
        )

    assert resp.status_code == 500
    assert len(created_paths) == 1
    assert not created_paths[0].exists(), "Temporary upload file survived an OCR error!"
