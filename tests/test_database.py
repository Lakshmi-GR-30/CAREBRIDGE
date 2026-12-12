"""Tests for offline SQLite database (carebridge.db), FAISS vector store, and Ollama chatbot wiring."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from database.db_manager import (
    check_interactions_sqlite,
    get_abbreviations,
    get_all_medicines,
    get_all_monographs,
    get_lasa_pairs,
    init_db,
)
from database.vector_store import build_vector_store, retrieve_monographs_for_medicines
from rag.chatbot import answer_followup_question, generate_prescription_explanation


def test_sqlite_seeded_with_40_plus_medicines_abbreviations_lasa_and_ddi() -> None:
    """Verify database/carebridge.db contains >= 40 medicines, required abbreviations, LASA, and DDI."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = init_db(Path(tmp_dir) / "carebridge.db", force_reseed=True)
        meds = get_all_medicines(db_file)
        abbrs = get_abbreviations(db_file)
        lasa = get_lasa_pairs(db_file)
        monographs = get_all_monographs(db_file)

        assert len(meds) >= 150
        assert len(monographs) >= 150
        for code in ("OD", "BD", "TDS", "HS", "SOS", "AC", "PC"):
            assert code in abbrs

        lasa_sets = {frozenset((pair["drug_a"], pair["drug_b"])) for pair in lasa}
        assert frozenset(("Celebrex", "Celexa")) in lasa_sets
        assert frozenset(("Hydralazine", "Hydroxyzine")) in lasa_sets

        ddi = check_interactions_sqlite(["Plavix", "Prilosec"], db_path=db_file)
        assert ddi["has_major_alerts"] is True
        assert ddi["interactions"][0]["severity"] == "Major"


def test_vector_store_builds_and_retrieves_confirmed_only() -> None:
    """Verify FAISS index builds over SQLite monographs and excludes uncertain items."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        db_file = init_db(tmp / "carebridge.db", force_reseed=True)
        index_dir = tmp / "faiss_index"
        build_vector_store(db_path=db_file, index_dir=index_dir, prefer_ollama=False, save=True)
        assert (index_dir / "embedding_meta.json").exists()

        parsed = {
            "confirmed_medicines": [
                {
                    "medicine_name": "Warfarin",
                    "dosage": "5mg",
                    "frequency": "OD",
                    "frequency_plain_english": "Once daily",
                    "duration": None,
                    "confidence": 0.94,
                }
            ],
            "uncertain_items_requiring_verification": [
                {"raw_text": "Tab. Celebrax 200mg OD", "confidence": 0.55}
            ],
        }
        result = retrieve_monographs_for_medicines(
            parsed,
            db_path=db_file,
            index_dir=index_dir,
            prefer_ollama=False,
        )
        assert result["queried_count"] == 1
        assert result["skipped_uncertain_count"] == 1
        assert result["retrieved_references"][0]["medicine_name"] == "Warfarin"


def test_ollama_chatbot_calls_local_api_and_enforces_guardrails(monkeypatch) -> None:
    """Verify rag/chatbot.py invokes local Ollama /api/generate when LLM_PROVIDER=ollama."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    with patch("rag.chatbot._call_ollama_generate", return_value="Grounded summary from Ollama.") as mock_gen:
        summary = generate_prescription_explanation(
            confirmed_medicines=[{"medicine_name": "Paracetamol", "dosage": "500mg", "frequency": "SOS"}],
            rag_references=[],
            uncertain_items=[],
            safety_alerts={"interactions": [], "duplicate_ingredients": []},
            use_llm=True,
        )
        assert summary["generation_mode"] == "ollama_local_grounded"
        assert "Ollama" in summary["explanation"]
        mock_gen.assert_called_once()

    # Diagnostic guardrail still blocks before hitting Ollama
    refusal = answer_followup_question(
        "What disease do I have?",
        session_context={"confirmed_medicines": [], "rag_references": [], "uncertain_items_requiring_verification": [], "safety_alerts": {}},
        use_llm=True,
    )
    assert refusal["refused"] is True
    assert refusal["generation_mode"] == "guardrail_refusal"


def test_real_world_parser_ignores_vitals_and_flags_unlisted_medicines() -> None:
    """Verify parser handles real-world formats, ignores vitals/headers, and preserves unlisted drugs."""
    from parser.prescription_parser import parse_prescription

    ocr_items = [
        {"text": "Dr. A. Sharma MBBS, MD — City Clinic", "confidence": 0.96},
        {"text": "Patient: Demo Age: 42 yrs Sex: M Date: 11/12/2026", "confidence": 0.96},
        {"text": "BP: 120/80 mmHg  SpO2: 98%  Pulse: 76 bpm", "confidence": 0.95},
        {"text": "1. Tab. Augmentin 625mg 1-0-1 after food for 5 days", "confidence": 0.94},
        {"text": "2. Cap. Pan-D 40mg/30mg OD before food", "confidence": 0.93},
        {"text": "3. Tab. Montair LC 10mg/5mg HS", "confidence": 0.92},
        {"text": "4. Tab. Azithral 500mg OD", "confidence": 0.95},
        {"text": "5. Tab. Zovexia 25mg BD", "confidence": 0.94},
    ]
    parsed = parse_prescription(ocr_items)
    confirmed_names = [m["medicine_name"] for m in parsed["confirmed_medicines"]]
    assert confirmed_names == ["Augmentin", "Pan-D", "Montair LC", "Azithromycin"]

    assert len(parsed["uncertain_items_requiring_verification"]) == 1
    unlisted = parsed["uncertain_items_requiring_verification"][0]
    assert unlisted["status"] == "unlisted"
    assert "Zovexia" in unlisted["raw_text"]
    assert any("not found in local reference database" in r for r in unlisted["reasons"])


def test_three_tier_lookup_caches_official_drug_and_falls_back_offline() -> None:
    """Verify Tier 2 official API auto-cache -> Tier 1 offline reuse, and Tier 3 Amber fallback."""
    from parser.prescription_parser import parse_prescription

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_file = init_db(Path(tmp_dir) / "carebridge.db", force_reseed=True)
        fake_official = {
            "canonical_name": "Lacosamide",
            "generic_name": "Lacosamide",
            "brand_names": ["Lacosamide", "Vimpat"],
            "drug_class": "Anticonvulsant",
            "documented_uses": "Indicated for partial-onset seizures.",
            "standard_instructions": "Take twice daily as prescribed.",
            "key_warnings": "May cause dizziness and cardiac rhythm changes.",
            "source_name": "openFDA / RxNorm",
        }

        def _mock_lookup(name: str):
            return fake_official if name.lower() == "lacosamide" else None

        ocr_items = [
            {"text": "1. Tab. Lacosamide 100mg BD", "confidence": 0.95},
            {"text": "2. Tab. Zovexia 25mg OD", "confidence": 0.94},
        ]

        with patch("parser.prescription_parser.lookup_official_medicine_info", side_effect=_mock_lookup):
            first_pass = parse_prescription(ocr_items, db_path=db_file, allow_external_lookup=True)

        assert [m["medicine_name"] for m in first_pass["confirmed_medicines"]] == ["Lacosamide"]
        assert first_pass["confirmed_medicines"][0]["verified_via"] == "openFDA / RxNorm"
        assert len(first_pass["uncertain_items_requiring_verification"]) == 1
        amber = first_pass["uncertain_items_requiring_verification"][0]
        assert amber["status"] == "unlisted"
        assert "not found in local reference database" in amber["reasons"][0]

        # Second pass with allow_external_lookup=False (100% offline) must resolve Lacosamide from Tier 1 SQLite
        second_pass = parse_prescription(
            [{"text": "1. Tab. Lacosamide 100mg BD", "confidence": 0.95}],
            db_path=db_file,
            allow_external_lookup=False,
        )
        assert [m["medicine_name"] for m in second_pass["confirmed_medicines"]] == ["Lacosamide"]


