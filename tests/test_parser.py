"""Tests for prescription parsing, abbreviation translation, LASA detection, and uncertainty gating."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from parser.prescription_parser import load_drug_dictionary, parse_prescription


def test_dictionary_has_at_least_20_medicines_and_lasa_pairs() -> None:
    """Verify data/drugs_dictionary.json contains 20+ medicines and required LASA pairs."""
    medicines = load_drug_dictionary()
    names = {m["canonical_name"] for m in medicines}
    assert len(names) >= 20
    for required in ("Celebrex", "Celexa", "Hydroxyzine", "Hydralazine"):
        assert required in names


def test_confirmed_medicines_and_abbreviation_translation() -> None:
    """Verify valid prescriptions parse cleanly with plain-English schedule translations."""
    ocr_items = [
        {"text": "Rx PRESCRIPTION", "confidence": 0.99},
        {"text": "1. Tab. Amoxicillin 500mg 1-0-1 PC for 5 days", "confidence": 0.94},
        {"text": "2. Tab. Paracetamol 650mg SOS", "confidence": 0.92},
        {"text": "3. Tab. Atorvastatin 20mg HS", "confidence": 0.96},
        {"text": "4. Tab. Pantoprazole 40mg OD AC for 2 weeks", "confidence": 0.95},
        {"text": "5. Cap. Azithromycin 500mg OD", "confidence": 0.91},
        {"text": "6. Tab. Ibuprofen 400mg TDS", "confidence": 0.93},
        {"text": "7. Tab. Cetirizine 10mg BD", "confidence": 0.91},
        {"text": "Follow up with your doctor", "confidence": 0.98},
    ]

    result = parse_prescription(ocr_items)
    confirmed = result["confirmed_medicines"]
    uncertain = result["uncertain_items_requiring_verification"]

    assert len(uncertain) == 0, f"Unexpected uncertain items: {uncertain}"
    assert len(confirmed) == 7

    by_name = {item["medicine_name"]: item for item in confirmed}
    assert by_name["Amoxicillin"]["dosage"] == "500mg"
    assert by_name["Amoxicillin"]["duration"] == "5 days"
    assert "1 in the morning, 0 in the afternoon, 1 at night" in by_name["Amoxicillin"]["frequency_plain_english"]
    assert "After meals" in by_name["Amoxicillin"]["frequency_plain_english"]

    assert by_name["Paracetamol"]["frequency_plain_english"] == "As needed (when required)"
    assert by_name["Atorvastatin"]["frequency_plain_english"] == "At bedtime"
    assert by_name["Pantoprazole"]["frequency_plain_english"] == "Once daily, Before meals"
    assert by_name["Pantoprazole"]["duration"] == "2 weeks"
    assert by_name["Ibuprofen"]["frequency_plain_english"] == "Three times daily"
    assert by_name["Cetirizine"]["frequency_plain_english"] == "Twice daily"


def test_low_confidence_tokens_are_flagged_not_guessed() -> None:
    """Any OCR token < 0.70 on a medication line must force verification."""
    ocr_items = [
        # Word-level bbox tokens where only '500mg' is low confidence (0.61)
        {"text": "Tab.", "confidence": 0.98, "bbox": [[50, 100], [100, 100], [100, 130], [50, 130]]},
        {"text": "Amoxicillin", "confidence": 0.95, "bbox": [[110, 100], [260, 100], [260, 130], [110, 130]]},
        {"text": "500mg", "confidence": 0.61, "bbox": [[270, 100], [360, 100], [360, 130], [270, 130]]},
        {"text": "BD", "confidence": 0.94, "bbox": [[370, 100], [420, 100], [420, 130], [370, 130]]},
        # Entire line low confidence (0.58)
        {"text": "Metformin 500mg OD", "confidence": 0.58, "bbox": [[50, 200], [360, 200], [360, 230], [50, 230]]},
    ]

    result = parse_prescription(ocr_items)
    assert len(result["confirmed_medicines"]) == 0
    assert len(result["uncertain_items_requiring_verification"]) == 2
    for item in result["uncertain_items_requiring_verification"]:
        assert any("Low OCR confidence" in reason for reason in item["reasons"])


def test_lasa_pairs_are_flagged_instead_of_guessed() -> None:
    """Close Look-Alike Sound-Alike matches must be flagged for confirmation."""
    ocr_items = [
        {"text": "1. Tab. Celebrax 200mg OD", "confidence": 0.93},
        {"text": "2. Tab. Hydroxazine 25mg HS", "confidence": 0.91},
        {"text": "3. Tab. Celexa 20mg OD", "confidence": 0.78},
    ]

    result = parse_prescription(ocr_items)
    assert len(result["confirmed_medicines"]) == 0
    uncertain = result["uncertain_items_requiring_verification"]
    assert len(uncertain) == 3

    celebrax_item, hydroxazine_item, celexa_item = uncertain
    assert any("LASA" in reason for reason in celebrax_item["reasons"])
    assert {"Celebrex", "Celexa"}.issubset({m["name"] for m in celebrax_item["possible_matches"]})

    assert any("LASA" in reason for reason in hydroxazine_item["reasons"])
    assert {"Hydroxyzine", "Hydralazine"}.issubset({m["name"] for m in hydroxazine_item["possible_matches"]})

    assert any("LASA" in reason for reason in celexa_item["reasons"])


def test_missing_or_ambiguous_dosage_and_frequency_are_flagged() -> None:
    """Missing or conflicting dosage/frequency must prevent automatic confirmation."""
    ocr_items = [
        {"text": "Tab. Metformin BD", "confidence": 0.95},
        {"text": "Tab. Ibuprofen 400mg for 3 days", "confidence": 0.95},
        {"text": "Tab. Paracetamol 500mg / 650mg SOS", "confidence": 0.95},
        {"text": "Tab. Cetirizine 10mg OD / BD", "confidence": 0.95},
    ]

    result = parse_prescription(ocr_items)
    assert len(result["confirmed_medicines"]) == 0
    uncertain = result["uncertain_items_requiring_verification"]
    assert len(uncertain) == 4

    assert any("Missing dosage" in r for r in uncertain[0]["reasons"])
    assert any("Missing frequency" in r for r in uncertain[1]["reasons"])
    assert any("Ambiguous dosage" in r for r in uncertain[2]["reasons"])
    assert any("Ambiguous frequency" in r for r in uncertain[3]["reasons"])


if __name__ == "__main__":
    sample_ocr = [
        {"text": "1. Tab. Amoxicillin 500mg 1-0-1 PC for 5 days", "confidence": 0.95},
        {"text": "2. Tab. Azithromycin 500mg OD", "confidence": 0.63},
        {"text": "3. Tab. Celebrax 200mg OD", "confidence": 0.92},
        {"text": "4. Tab. Hydroxazine 25mg HS", "confidence": 0.90},
        {"text": "5. Tab. Metformin BD", "confidence": 0.94},
    ]
    parsed = parse_prescription(sample_ocr)
    print("\n=== CAREBRIDGE AI Prescription Parser Output ===")
    print(json.dumps(parsed, indent=2))

    test_dictionary_has_at_least_20_medicines_and_lasa_pairs()
    test_confirmed_medicines_and_abbreviation_translation()
    test_low_confidence_tokens_are_flagged_not_guessed()
    test_lasa_pairs_are_flagged_instead_of_guessed()
    test_missing_or_ambiguous_dosage_and_frequency_are_flagged()
    print("\nAll parser verification checks passed.")
