"""Tier 2 official API lookup (NLM RxNorm + openFDA Drug Label) for unlisted medicines.

Called ONLY when a medicine line passes OCR confidence (>= 0.70) and is not found
in local Tier 1 SQLite/FAISS databases. Uses a strict 4-second timeout so offline
mode or slow networks never stall prescription analysis.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

RXNORM_DRUGS_URL = "https://rxnav.nlm.nih.gov/REST/drugs.json"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
DEFAULT_API_TIMEOUT_SECONDS = 4.0


def _clean_label_snippet(raw_list: Any, *, fallback: str, max_chars: int = 280) -> str:
    """Extract a clean, readable 1–2 sentence snippet from an openFDA label field."""
    if not raw_list or not isinstance(raw_list, list):
        return fallback
    text = re.sub(r"\s+", " ", str(raw_list[0] or "")).strip()
    if not text:
        return fallback
    # Strip common section prefixes like "1 INDICATIONS AND USAGE " or "WARNINGS AND PRECAUTIONS "
    text = re.sub(
        r"^(?:\d+(?:\.\d+)?\s+)?(?:INDICATIONS AND USAGE|DOSAGE AND ADMINISTRATION|WARNINGS AND PRECAUTIONS|WARNINGS|BOXED WARNING)[:\s-]*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    if len(text) <= max_chars:
        return text
    truncated = text[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:")
    return f"{truncated}..."


def lookup_rxnorm_drug(
    drug_name: str,
    *,
    timeout: float = DEFAULT_API_TIMEOUT_SECONDS,
) -> dict[str, Any] | None:
    """Query NLM RxNorm `/REST/drugs.json` with a strict timeout."""
    clean_name = (drug_name or "").strip()
    if len(clean_name) < 3:
        return None
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(RXNORM_DRUGS_URL, params={"name": clean_name})
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        return None

    groups = payload.get("drugGroup", {}).get("conceptGroup", []) or []
    concepts: list[dict[str, Any]] = []
    for group in groups:
        props = group.get("conceptProperties") or []
        for prop in props:
            if isinstance(prop, dict) and prop.get("name"):
                concepts.append(prop)

    if not concepts:
        return None

    first = concepts[0]
    raw_concept_name = str(first.get("name", "")).strip()
    # Extract base ingredient/product token before strength if present
    base_title = clean_name.title()
    return {
        "rxcui": first.get("rxcui"),
        "concept_name": raw_concept_name,
        "generic_name": base_title,
        "brand_names": [base_title],
    }


def lookup_openfda_label(
    drug_name: str,
    *,
    timeout: float = DEFAULT_API_TIMEOUT_SECONDS,
) -> dict[str, Any] | None:
    """Query openFDA Drug Label API for verified indications and warnings."""
    clean_name = re.sub(r'["\\]+', "", (drug_name or "").strip())
    if len(clean_name) < 3:
        return None

    encoded = quote(clean_name, safe="")
    search_query = f'openfda.brand_name:"{encoded}"+openfda.generic_name:"{encoded}"'
    url = f"{OPENFDA_LABEL_URL}?search={search_query}&limit=1"

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url)
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        return None

    results = payload.get("results") or []
    if not results:
        return None

    label = results[0]
    openfda = label.get("openfda") or {}
    generics = [str(g).strip().title() for g in openfda.get("generic_name", []) if str(g).strip()]
    brands = [str(b).strip().title() for b in openfda.get("brand_name", []) if str(b).strip()]
    pharm_classes = [str(c).strip() for c in openfda.get("pharm_class_epc", []) if str(c).strip()]

    generic_name = generics[0] if generics else clean_name.title()
    canonical_name = clean_name.title()
    uses = _clean_label_snippet(
        label.get("indications_and_usage") or label.get("purpose"),
        fallback=f"Verified FDA-labeled medication ({generic_name}). Confirm specific clinical indication with your doctor or pharmacist.",
    )
    instructions = _clean_label_snippet(
        label.get("dosage_and_administration"),
        fallback="Take strictly as prescribed on your prescription label.",
        max_chars=240,
    )
    warnings = _clean_label_snippet(
        label.get("boxed_warning") or label.get("warnings_and_cautions") or label.get("warnings"),
        fallback="Consult your doctor or pharmacist for full contraindications, side effects, and drug interactions.",
    )

    return {
        "canonical_name": canonical_name,
        "generic_name": generic_name,
        "brand_names": list(dict.fromkeys([canonical_name, *brands[:5]])),
        "drug_class": pharm_classes[0] if pharm_classes else "FDA-labeled prescription medication",
        "documented_uses": uses,
        "standard_instructions": instructions,
        "key_warnings": warnings,
        "source_name": "openFDA / RxNorm",
    }


def lookup_official_medicine_info(
    drug_name: str,
    *,
    timeout: float = DEFAULT_API_TIMEOUT_SECONDS,
) -> dict[str, Any] | None:
    """Tier 2 resolution: verify unlisted drug via NLM RxNorm and openFDA (strict 4s timeout)."""
    clean_name = (drug_name or "").strip()
    if len(clean_name) < 3 or not re.search(r"[a-zA-Z]{3,}", clean_name):
        return None

    fda_info = lookup_openfda_label(clean_name, timeout=timeout)
    rxnorm_info = lookup_rxnorm_drug(clean_name, timeout=timeout)

    if fda_info is None and rxnorm_info is None:
        return None

    if fda_info is not None:
        if rxnorm_info and rxnorm_info.get("concept_name"):
            fda_info["rxnorm_concept"] = rxnorm_info["concept_name"]
        return fda_info

    # RxNorm confirmed concept even if openFDA label search had no direct hit
    assert rxnorm_info is not None
    canonical = clean_name.title()
    return {
        "canonical_name": canonical,
        "generic_name": rxnorm_info.get("generic_name", canonical),
        "brand_names": rxnorm_info.get("brand_names", [canonical]),
        "drug_class": "RxNorm-verified medication",
        "documented_uses": (
            f"Verified medication concept in NLM RxNorm ({rxnorm_info['concept_name']}). "
            "Ask your prescribing doctor or pharmacist about your specific indication."
        ),
        "standard_instructions": "Follow the exact dosage and schedule on your prescription.",
        "key_warnings": "Consult your doctor or pharmacist for full label warnings and drug-interaction checks.",
        "source_name": "openFDA / RxNorm",
    }
