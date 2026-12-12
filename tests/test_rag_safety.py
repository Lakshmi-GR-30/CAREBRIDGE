"""Verification tests for CAREBRIDGE AI RAG retrieval and deterministic safety checker."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rag.rag_engine import (
    build_faiss_index,
    load_medical_references,
    retrieve_for_confirmed_medicines,
)
from safety.interaction_checker import check_medication_safety, load_interactions


def test_reference_and_interaction_datasets_present() -> None:
    """Verify data/medical_references.json (>= 20 meds) and data/drug_interactions.json (10-15+ pairs)."""
    refs = load_medical_references()
    assert len(refs) >= 20
    for ref in refs:
        assert ref["generic_name"]
        assert ref["documented_uses"]
        assert ref["standard_instructions"]
        assert ref["key_warnings"]
        assert ref["source_name"]

    interactions = load_interactions()
    assert len(interactions) >= 10
    severities = {rule["severity"] for rule in interactions}
    assert {"Major", "Moderate", "Minor"}.issubset(severities)


def test_faiss_retrieval_queries_only_confirmed_medicines() -> None:
    """Confirm FAISS retrieval grounds ONLY confirmed_medicines with source citations."""
    parsed_payload = {
        "confirmed_medicines": [
            {
                "medicine_name": "Amoxicillin",
                "dosage": "500mg",
                "frequency": "1-0-1 PC",
                "frequency_plain_english": "1 in the morning, 0 in the afternoon, 1 at night (twice daily), After meals",
                "duration": "5 days",
                "confidence": 0.95,
            },
            {
                "medicine_name": "Metformin",
                "dosage": "500mg",
                "frequency": "OD",
                "frequency_plain_english": "Once daily",
                "duration": None,
                "confidence": 0.96,
            },
        ],
        "uncertain_items_requiring_verification": [
            {
                "raw_text": "Tab. Celebrax 200mg OD",
                "candidate_medicine": "Celebrax",
                "confidence": 0.62,
                "reasons": ["Low OCR confidence (< 0.70)", "LASA ambiguity"],
            }
        ],
    }

    with tempfile.TemporaryDirectory() as tmp_dir:
        store = build_faiss_index(index_dir=Path(tmp_dir) / "faiss_index", save=True)
        rag_result = retrieve_for_confirmed_medicines(parsed_payload, vectorstore=store)

    assert rag_result["queried_count"] == 2
    assert rag_result["skipped_uncertain_count"] == 1
    retrieved_names = [r["medicine_name"] for r in rag_result["retrieved_references"]]
    assert retrieved_names == ["Amoxicillin", "Metformin"]
    assert "Celebrax" not in retrieved_names

    for item in rag_result["retrieved_references"]:
        assert item["source_name"]
        assert item["documented_uses"]
        assert item["standard_instructions"]
        assert item["key_warnings"]
        assert item["grounded_context"]


def test_major_drug_interaction_and_brand_aliases() -> None:
    """Known interacting drugs (and their brand aliases) must trigger Major safety alerts."""
    # Generic names: Clopidogrel + Omeprazole -> Major interaction
    report_generic = check_medication_safety(["Clopidogrel", "Omeprazole"])
    assert report_generic["has_major_alerts"] is True
    assert len(report_generic["interactions"]) == 1
    alert = report_generic["interactions"][0]
    assert alert["severity"] == "Major"
    assert "clopidogrel" in alert["explanation"].lower()

    # Brand names: Plavix (Clopidogrel) + Prilosec (Omeprazole) -> Major interaction
    report_brands = check_medication_safety(["Plavix", "Prilosec"])
    assert report_brands["has_major_alerts"] is True
    assert report_brands["interactions"][0]["severity"] == "Major"


def test_duplicate_active_ingredient_across_brands() -> None:
    """Different brand names sharing the same active generic ingredient must be flagged."""
    report = check_medication_safety(["Crocin", "Tylenol"])
    assert report["has_major_alerts"] is True
    assert len(report["duplicate_ingredients"]) == 1
    dup = report["duplicate_ingredients"][0]
    assert dup["generic_name"] == "Paracetamol"
    assert dup["detected_entries"] == ["Crocin", "Tylenol"]
    assert dup["severity"] == "Major"


def test_moderate_and_minor_interactions() -> None:
    """Verify Moderate and Minor interactions are sorted after Major interactions."""
    report = check_medication_safety(["Ibuprofen", "Lisinopril", "Levothyroxine", "Omeprazole"])
    severities = [item["severity"] for item in report["interactions"]]
    assert "Moderate" in severities
    assert "Minor" in severities
    assert severities.index("Moderate") < severities.index("Minor")


if __name__ == "__main__":
    # Build local FAISS index in data/faiss_index and demonstrate both modules end-to-end
    store = build_faiss_index(save=True)
    demo_parsed = {
        "confirmed_medicines": [
            {
                "medicine_name": "Clopidogrel",
                "dosage": "75mg",
                "frequency": "OD",
                "frequency_plain_english": "Once daily",
                "duration": "30 days",
                "confidence": 0.96,
            },
            {
                "medicine_name": "Omeprazole",
                "dosage": "20mg",
                "frequency": "OD AC",
                "frequency_plain_english": "Once daily, Before meals",
                "duration": "30 days",
                "confidence": 0.94,
            },
        ],
        "uncertain_items_requiring_verification": [
            {"raw_text": "Tab. Hydroxazine 25mg HS", "confidence": 0.61}
        ],
    }

    rag_output = retrieve_for_confirmed_medicines(demo_parsed, vectorstore=store)
    safety_output = check_medication_safety(demo_parsed)

    print("\n=== CAREBRIDGE AI RAG Retrieval Output ===")
    print(json.dumps(rag_output, indent=2))
    print("\n=== CAREBRIDGE AI Safety Interaction Report ===")
    print(json.dumps(safety_output, indent=2))

    test_reference_and_interaction_datasets_present()
    test_faiss_retrieval_queries_only_confirmed_medicines()
    test_major_drug_interaction_and_brand_aliases()
    test_duplicate_active_ingredient_across_brands()
    test_moderate_and_minor_interactions()
    print("\nAll RAG and safety verification checks passed.")
