"""Deterministic medication safety checker for CAREBRIDGE AI.

Detects:
1. Known drug-drug interactions (Major, Moderate, Minor) via local JSON lookup.
2. Duplicate active generic ingredients across different brand names or aliases.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from database.db_manager import check_interactions_sqlite

DEFAULT_INTERACTIONS_PATH = Path(__file__).resolve().parent.parent / "data" / "drug_interactions.json"
DEFAULT_DICTIONARY_PATH = Path(__file__).resolve().parent.parent / "data" / "drugs_dictionary.json"
DEFAULT_REFERENCES_PATH = Path(__file__).resolve().parent.parent / "data" / "medical_references.json"

SEVERITY_ORDER: dict[str, int] = {"Major": 0, "Moderate": 1, "Minor": 2}


def load_interactions(interactions_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load local drug-drug interaction rules from JSON."""
    path = Path(interactions_path) if interactions_path else DEFAULT_INTERACTIONS_PATH
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    rules = payload.get("interactions", payload) if isinstance(payload, dict) else payload
    if not isinstance(rules, list):
        raise ValueError(f"Invalid interactions format in {path}")
    return rules


def _clean_generic_label(raw_generic: str) -> str:
    """Normalize display generic names like 'Paracetamol (Acetaminophen)' -> 'Paracetamol'."""
    return raw_generic.split("(")[0].strip()


def build_alias_to_generic_map(
    *,
    dictionary_path: str | Path | None = None,
    references_path: str | Path | None = None,
) -> dict[str, dict[str, str]]:
    """Build a lowercase lookup mapping brand names, aliases, and generics to canonical active ingredients."""
    dict_path = Path(dictionary_path) if dictionary_path else DEFAULT_DICTIONARY_PATH
    ref_path = Path(references_path) if references_path else DEFAULT_REFERENCES_PATH

    ref_generic_by_canonical: dict[str, str] = {}
    ref_brands_by_canonical: dict[str, list[str]] = {}
    if ref_path.exists():
        with ref_path.open("r", encoding="utf-8") as f:
            ref_payload = json.load(f)
        for ref in ref_payload.get("references", []):
            canonical = ref.get("canonical_name") or _clean_generic_label(ref["generic_name"])
            generic = _clean_generic_label(ref["generic_name"])
            ref_generic_by_canonical[canonical.lower()] = generic
            ref_brands_by_canonical[canonical.lower()] = list(ref.get("brand_names", []))

    alias_map: dict[str, dict[str, str]] = {}

    if dict_path.exists():
        with dict_path.open("r", encoding="utf-8") as f:
            dict_payload = json.load(f)
        for entry in dict_payload.get("medicines", []):
            canonical = entry["canonical_name"]
            generic = ref_generic_by_canonical.get(canonical.lower(), canonical)
            all_names = [
                canonical,
                generic,
                *entry.get("aliases", []),
                *ref_brands_by_canonical.get(canonical.lower(), []),
            ]
            # Handle common dual naming like Acetaminophen -> Paracetamol
            if canonical.lower() == "paracetamol":
                all_names.append("Acetaminophen")
            if canonical.lower() == "salbutamol":
                all_names.append("Albuterol")

            info = {"canonical_name": canonical, "generic_name": generic}
            for name in all_names:
                key = str(name).strip().lower()
                if key:
                    alias_map[key] = info

    return alias_map


def _extract_input_names(
    medicines_input: list[str | dict[str, Any]] | dict[str, Any],
) -> tuple[list[str], int]:
    """Extract medicine name strings from string lists, confirmed dicts, or parser output."""
    if isinstance(medicines_input, dict):
        confirmed = medicines_input.get("confirmed_medicines", [])
        uncertain = medicines_input.get("uncertain_items_requiring_verification", [])
        names = [
            str(item.get("medicine_name") or "").strip()
            for item in confirmed
            if str(item.get("medicine_name") or "").strip()
        ]
        return names, len(uncertain)

    names: list[str] = []
    for entry in medicines_input:
        if isinstance(entry, str):
            if entry.strip():
                names.append(entry.strip())
        elif isinstance(entry, dict):
            name = str(entry.get("medicine_name") or entry.get("name") or "").strip()
            if name:
                names.append(name)
    return names, 0


def check_medication_safety(
    medicines_input: list[str | dict[str, Any]] | dict[str, Any],
    *,
    interactions_path: str | Path | None = None,
    dictionary_path: str | Path | None = None,
    references_path: str | Path | None = None,
) -> dict[str, Any]:
    """Deterministically check drug-drug interactions and duplicate active ingredients.

    Args:
        medicines_input: List of drug/brand names, list of confirmed medicine dicts,
            or full parser output dict (from which only ``confirmed_medicines`` are checked).

    Returns:
        Dictionary containing normalized medicines, DDI alerts sorted by severity,
        duplicate active ingredient alerts, and an overall ``has_major_alerts`` flag.
    """
    if interactions_path is None and dictionary_path is None and references_path is None:
        return check_interactions_sqlite(medicines_input)

    raw_names, unconfirmed_count = _extract_input_names(medicines_input)
    alias_map = build_alias_to_generic_map(
        dictionary_path=dictionary_path,
        references_path=references_path,
    )
    rules = load_interactions(interactions_path)

    normalized: list[dict[str, str]] = []
    by_generic: dict[str, list[str]] = defaultdict(list)

    for raw_name in raw_names:
        resolved = alias_map.get(raw_name.lower())
        canonical = resolved["canonical_name"] if resolved else raw_name
        generic = resolved["generic_name"] if resolved else raw_name
        normalized.append(
            {
                "input_name": raw_name,
                "canonical_name": canonical,
                "generic_name": generic,
            }
        )
        by_generic[generic.lower()].append(raw_name)

    # 1. Duplicate active generic ingredient detection (including across brand names)
    duplicate_ingredients: list[dict[str, Any]] = []
    for generic_key, occurrences in by_generic.items():
        if len(occurrences) > 1:
            display_generic = next(
                item["generic_name"]
                for item in normalized
                if item["generic_name"].lower() == generic_key
            )
            duplicate_ingredients.append(
                {
                    "generic_name": display_generic,
                    "detected_entries": occurrences,
                    "severity": "Major",
                    "warning": (
                        f"Duplicate active ingredient detected: {', '.join(occurrences)} all "
                        f"contain {display_generic}. Taking multiple products with the same "
                        "active ingredient can cause accidental overdose; confirm with your "
                        "doctor or pharmacist."
                    ),
                }
            )

    # 2. Drug-drug interaction lookup across unique canonical/generic pairs
    interaction_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for rule in rules:
        a_info = alias_map.get(rule["drug_a"].lower(), {"canonical_name": rule["drug_a"], "generic_name": rule["drug_a"]})
        b_info = alias_map.get(rule["drug_b"].lower(), {"canonical_name": rule["drug_b"], "generic_name": rule["drug_b"]})
        keys_a = {rule["drug_a"].lower(), a_info["canonical_name"].lower(), a_info["generic_name"].lower()}
        keys_b = {rule["drug_b"].lower(), b_info["canonical_name"].lower(), b_info["generic_name"].lower()}
        for ka in keys_a:
            for kb in keys_b:
                pair_key = tuple(sorted((ka, kb)))
                interaction_lookup[pair_key] = rule

    interactions_found: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            med_1 = normalized[i]
            med_2 = normalized[j]
            if med_1["generic_name"].lower() == med_2["generic_name"].lower():
                continue

            pair_canonical = tuple(sorted((med_1["canonical_name"].lower(), med_2["canonical_name"].lower())))
            if pair_canonical in seen_pairs:
                continue

            rule = interaction_lookup.get(pair_canonical) or interaction_lookup.get(
                tuple(sorted((med_1["generic_name"].lower(), med_2["generic_name"].lower())))
            )
            if rule:
                seen_pairs.add(pair_canonical)
                interactions_found.append(
                    {
                        "medicine_1": med_1["input_name"],
                        "medicine_2": med_2["input_name"],
                        "generic_1": med_1["generic_name"],
                        "generic_2": med_2["generic_name"],
                        "severity": rule["severity"],
                        "explanation": rule["explanation"],
                        "source_name": rule.get("source_name", "Local DDI Reference"),
                    }
                )

    interactions_found.sort(key=lambda item: SEVERITY_ORDER.get(item["severity"], 99))

    has_major_alerts = any(i["severity"] == "Major" for i in interactions_found) or bool(
        duplicate_ingredients
    )

    return {
        "normalized_medicines": normalized,
        "interactions": interactions_found,
        "duplicate_ingredients": duplicate_ingredients,
        "has_major_alerts": has_major_alerts,
        "unconfirmed_items_excluded": unconfirmed_count,
        "disclaimer": (
            "Safety checks cover confirmed medicines only. Always verify potential "
            "interactions and unconfirmed prescription items with your doctor or pharmacist."
        ),
    }
