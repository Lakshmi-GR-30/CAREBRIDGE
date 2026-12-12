"""Prescription parser and strict uncertainty detector for CAREBRIDGE AI.

Extracts candidate medicine names, dosages, frequencies, and durations from OCR
output, translates standard prescription abbreviations into plain English,
matches medicine names against ``data/drugs_dictionary.json`` using rapidfuzz,
and routes any low-confidence (< 0.70), LASA-ambiguous, or incomplete items
to ``uncertain_items_requiring_verification`` instead of guessing.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from database.db_manager import (
    find_medicine_by_name,
    get_all_medicines,
    upsert_medicine_and_monograph,
)
from database.vector_store import cache_monograph_in_vector_store
from parser.external_lookup import lookup_official_medicine_info

DEFAULT_DICTIONARY_PATH = Path(__file__).resolve().parent.parent / "data" / "drugs_dictionary.json"
DEFAULT_CONFIDENCE_THRESHOLD = float(os.getenv("OCR_CONFIDENCE_THRESHOLD", "0.70"))

# Abbreviations & natural-language schedule mappings
FREQUENCY_TRANSLATIONS: dict[str, str] = {
    "OD": "Once daily",
    "Q24H": "Once daily",
    "ONCE DAILY": "Once daily",
    "ONCE A DAY": "Once daily",
    "BD": "Twice daily",
    "BID": "Twice daily",
    "TWICE DAILY": "Twice daily",
    "TWICE A DAY": "Twice daily",
    "TDS": "Three times daily",
    "TID": "Three times daily",
    "THRICE DAILY": "Three times daily",
    "THREE TIMES DAILY": "Three times daily",
    "QID": "Four times daily",
    "FOUR TIMES DAILY": "Four times daily",
    "HS": "At bedtime",
    "QHS": "At bedtime",
    "AT BEDTIME": "At bedtime",
    "SOS": "As needed (when required)",
    "PRN": "As needed (when required)",
    "AS NEEDED": "As needed (when required)",
    "STAT": "Immediately (single dose)",
}

MEAL_TIMING_TRANSLATIONS: dict[str, str] = {
    "AC": "Before meals",
    "BEFORE MEAL": "Before meals",
    "BEFORE MEALS": "Before meals",
    "BEFORE FOOD": "Before meals",
    "BEFORE BREAKFAST": "Before breakfast",
    "BEFORE DINNER": "Before dinner",
    "EMPTY STOMACH": "Before food (empty stomach)",
    "PC": "After meals",
    "AFTER MEAL": "After meals",
    "AFTER MEALS": "After meals",
    "AFTER FOOD": "After meals",
    "AFTER BREAKFAST": "After breakfast",
    "AFTER DINNER": "After dinner",
    "NIGHT": "At night",
    "AT NIGHT": "At night",
    "MORNING": "In the morning",
    "EVENING": "In the evening",
}

DOSAGE_FORM_PATTERN = re.compile(
    r"\b(?:tab(?:let)?s?|cap(?:sule)?s?|syr(?:up)?|inj(?:ection)?|susp(?:ension)?|"
    r"drops?|cream|oint(?:ment)?|gel|inhaler|spray|rx)\b\.?:?",
    re.IGNORECASE,
)

LEADING_BULLET_PATTERN = re.compile(r"^\s*(?:\d+\s*[.)_:]?\s+|[-*•.]\s*)+")
LIQUID_STRENGTH_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm|iu|units)\s*/\s*(\d+(?:\.\d+)?)\s*(ml)\b",
    re.IGNORECASE,
)
COMBO_DOSAGE_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm|ml|iu|units|%)?\s*/\s*(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm|ml|iu|units|%)(?![a-zA-Z0-9])",
    re.IGNORECASE,
)
DOSAGE_PATTERN = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|ug|g|gm|ml|iu|units|%)(?![a-zA-Z0-9])",
    re.IGNORECASE,
)
NUMERIC_SCHEDULE_PATTERN = re.compile(
    r"\b(\d+(?:/\d+)?)\s*-\s*(\d+(?:/\d+)?)\s*-\s*(\d+(?:/\d+)?)\b"
)
FREQ_TOKEN_PATTERN = re.compile(
    r"\b(OD|Q24H|BD|BID|TDS|TID|QID|HS|QHS|SOS|PRN|STAT|"
    r"once\s+daily|once\s+a\s+day|twice\s+daily|twice\s+a\s+day|"
    r"thrice\s+daily|three\s+times\s+daily|four\s+times\s+daily|"
    r"at\s+bedtime|as\s+needed)\b",
    re.IGNORECASE,
)
TIMING_TOKEN_PATTERN = re.compile(
    r"\b(AC|PC|empty\s+stomach|before\s+(?:meals?|food|breakfast|dinner)|"
    r"after\s+(?:meals?|food|breakfast|dinner)|at\s+night|night|morning|evening)\b",
    re.IGNORECASE,
)
NON_MED_LINE_PATTERN = re.compile(
    r"\b(?:prescription|outpatient|sample|follow\s*up|pharmacist|hospital|clinic|medical\s+center|"
    r"reg\.?\s*no|mbbs|md\b|ms\b|bds|dr\.|doctor|patient\s*(?:name|id)?|uhid|age\s*[:/_]|next\s+review|"
    r"gender\s*[:/]|sex\s*[:/]|date\s*[:/]|vitals?|b\.?p\.?|mmhg|spo2|pulse|bpm|temp(?:erature)?|"
    r"weight|wt\s*[:=]|ht\s*[:=]|bmi|diagnosis|chief\s+complaint|advice|signature)\b",
    re.IGNORECASE,
)
RX_MARKER_PATTERN = re.compile(r"^\s*(?:[rp]x\b.*|r)\s*$", re.IGNORECASE)
ADVICE_STOP_PATTERN = re.compile(
    r"^\s*(?:advice\b|next\s+review\b|doctor'?s?\s+signature\b|follow[\s-]*up\s+instructions?\b)",
    re.IGNORECASE,
)
STARTS_NEW_MED_PATTERN = re.compile(
    r"^\s*(?:\d+\s*[.)_:]\s*|\d+\s+(?=(?:tab|cap|syr|inj|susp|drops?|cream|oint|gel)\b)|"
    r"(?:tab(?:let)?s?|cap(?:sule)?s?|syr(?:up)?|inj(?:ection)?|susp(?:ension)?|drops?|cream|oint(?:ment)?|gel|inhaler|spray)\b\.?:?)",
    re.IGNORECASE,
)
SUBLINE_SCHEDULE_PATTERN = re.compile(
    r"^\s*(?:[-–—•]\s*|"
    r"(?:\d+(?:\.\d+|/\d+)?\s*)?(?:tablets?|capsules?|ml|tsp|drops?|puffs?)\b|"
    r"(?:once|twice|thrice|three\s+times|four\s+times|before\s+(?:food|meals?|breakfast|dinner)|"
    r"after\s+(?:food|meals?|breakfast|dinner)|at\s+(?:night|bedtime)|morning|night|evening|"
    r"OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|AC|PC|1-0-1|1-1-1|1-0-0|0-0-1)\b)",
    re.IGNORECASE,
)
DURATION_PATTERN = re.compile(
    r"\b(?:for|x|×)?\s*(\d+)\s*(days?|weeks?|wks?|months?|mos?)\b",
    re.IGNORECASE,
)
UNIT_DOSE_NOISE_PATTERN = re.compile(
    r"\b\d+(?:/\d+)?\s*(?:tab(?:let)?s?|cap(?:sule)?s?|tsp|ml|drops?|puffs?)\b",
    re.IGNORECASE,
)
AMBIGUOUS_SEPARATOR_PATTERN = re.compile(r"(?:\?|\bor\b|/)", re.IGNORECASE)


def load_drug_dictionary(
    dictionary_path: str | Path | None = None,
    *,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Load the medicine reference dictionary from SQLite (or explicit JSON path)."""
    if dictionary_path is None:
        return get_all_medicines(db_path=db_path)
    path = Path(dictionary_path)
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    medicines = payload.get("medicines", payload) if isinstance(payload, dict) else payload
    if not isinstance(medicines, list):
        raise ValueError(f"Invalid drug dictionary format in {path}")
    return medicines


def _group_ocr_items_into_lines(ocr_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group word/token OCR outputs into horizontal prescription lines.

    Items without a 4-point ``bbox`` are treated as standalone lines so unit tests
    can supply either raw OCR boxes or simplified ``{text, confidence}`` records.
    """
    if not ocr_items:
        return []

    has_bboxes = all(
        isinstance(item.get("bbox"), list) and len(item["bbox"]) >= 4
        for item in ocr_items
    )
    if not has_bboxes:
        lines: list[dict[str, Any]] = []
        for item in ocr_items:
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            conf = float(item.get("confidence", 0.0))
            lines.append(
                {
                    "text": text,
                    "tokens": [{"text": text, "confidence": conf}],
                    "min_confidence": round(conf, 4),
                }
            )
        return lines

    def _metrics(item: dict[str, Any]) -> tuple[float, float, float]:
        bbox = item["bbox"]
        ys = [pt[1] for pt in bbox]
        xs = [pt[0] for pt in bbox]
        return (min(ys) + max(ys)) / 2.0, max(1.0, float(max(ys) - min(ys))), float(min(xs))

    annotated = sorted(((*_metrics(it), it) for it in ocr_items if str(it.get("text", "")).strip()), key=lambda r: r[0])
    rows: list[list[tuple[float, float, float, dict[str, Any]]]] = []
    for entry in annotated:
        y_center, height, _, _ = entry
        if not rows:
            rows.append([entry])
            continue
        current = rows[-1]
        row_y = sum(r[0] for r in current) / len(current)
        row_h = min(r[1] for r in current)
        if abs(y_center - row_y) <= max(15.0, 0.35 * min(height, row_h)):
            current.append(entry)
        else:
            rows.append([entry])

    grouped: list[dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda r: r[2])
        tokens = [
            {"text": str(r[3]["text"]).strip(), "confidence": float(r[3].get("confidence", 0.0))}
            for r in row
        ]
        grouped.append(
            {
                "text": " ".join(t["text"] for t in tokens),
                "tokens": tokens,
                "min_confidence": round(min(t["confidence"] for t in tokens), 4),
            }
        )
    return grouped


def _isolate_rx_zone_and_merge_sublines(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Start capturing at Rx/R/Px OR first medicine line, stop at Advice/Next Review, and attach sub-lines."""
    if not lines:
        return []

    start_idx = 0
    for idx, line in enumerate(lines):
        text = line["text"].strip()
        if not text:
            continue
        if STARTS_NEW_MED_PATTERN.match(text):
            # Capture immediately from the very first numbered/dosage line even if "Rx" was missed.
            start_idx = idx
            break
        if RX_MARKER_PATTERN.match(text):
            # Only advance past Rx/R/Px if at least one line follows it.
            start_idx = idx + 1 if idx + 1 < len(lines) else idx
            break

    merged: list[dict[str, Any]] = []
    for line in lines[start_idx:]:
        text = line["text"].strip()
        if not text:
            continue
        if RX_MARKER_PATTERN.match(text):
            continue
        if ADVICE_STOP_PATTERN.match(text):
            break

        if (
            merged
            and not STARTS_NEW_MED_PATTERN.match(text)
            and SUBLINE_SCHEDULE_PATTERN.match(text)
        ):
            prev = merged[-1]
            prev["text"] = f"{prev['text']} {text}"
            prev["tokens"] = [*prev["tokens"], *line["tokens"]]
            prev["min_confidence"] = round(min(prev["min_confidence"], line["min_confidence"]), 4)
        else:
            merged.append(
                {
                    "text": text,
                    "tokens": list(line["tokens"]),
                    "primary_tokens": list(line["tokens"]),
                    "min_confidence": line["min_confidence"],
                }
            )
    return merged


def _translate_numeric_schedule(schedule_str: str) -> str:
    """Translate regimens like '1-0-1' into plain English."""
    match = NUMERIC_SCHEDULE_PATTERN.search(schedule_str)
    if not match:
        return schedule_str
    m, a, n = match.groups()
    parts = [f"{m} in the morning", f"{a} in the afternoon", f"{n} at night"]
    non_zero = sum(1 for val in (m, a, n) if val != "0")
    summary_map = {1: "once daily", 2: "twice daily", 3: "three times daily"}
    summary = summary_map.get(non_zero)
    joined = ", ".join(parts)
    return f"{joined} ({summary})" if summary else joined


def _extract_dosage(line_text: str) -> tuple[str | None, bool, list[str]]:
    """Extract normalized single or combination dosage string and detect ambiguity."""
    liquid_match = LIQUID_STRENGTH_PATTERN.search(line_text)
    if liquid_match:
        formatted = (
            f"{liquid_match.group(1)}{liquid_match.group(2).lower()}/"
            f"{liquid_match.group(3)}{liquid_match.group(4).lower()}"
        )
        ambiguous = "?" in line_text[max(0, liquid_match.start() - 4) : min(len(line_text), liquid_match.end() + 4)]
        return formatted, ambiguous, [liquid_match.group(0)]

    combo_matches = list(COMBO_DOSAGE_PATTERN.finditer(line_text))
    # Treat tight slashes without spaces (e.g. 500mg/125mg or 500/125mg) as combo strengths,
    # while spaced alternatives (e.g. "500mg / 650mg") remain ambiguous options.
    tight_combos = [m for m in combo_matches if " / " not in m.group(0)]
    if tight_combos and not re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ug|g|gm|ml|iu|units|%)\s+(?:/|or)\s+\d+", line_text, re.IGNORECASE):
        m = tight_combos[0]
        unit1 = (m.group(2) or m.group(4)).lower()
        unit2 = m.group(4).lower()
        formatted = f"{m.group(1)}{unit1}/{m.group(3)}{unit2}"
        ambiguous = "?" in line_text[max(0, m.start() - 4) : min(len(line_text), m.end() + 4)]
        return formatted, ambiguous, [m.group(0)]

    matches = list(DOSAGE_PATTERN.finditer(line_text))
    if not matches:
        return None, False, []

    formatted = [f"{m.group(1)}{m.group(2).lower()}" for m in matches]
    unique_formatted = list(dict.fromkeys(formatted))
    ambiguous = len(unique_formatted) > 1

    # Check immediate neighborhood of dosage match for '?' or 'or' / '/'
    for m in matches:
        window_start = max(0, m.start() - 4)
        window_end = min(len(line_text), m.end() + 4)
        if "?" in line_text[window_start:window_end]:
            ambiguous = True

    return unique_formatted[0] if not ambiguous else " / ".join(unique_formatted), ambiguous, [m.group(0) for m in matches]


def _extract_frequency(line_text: str) -> tuple[str | None, str | None, bool, list[str]]:
    """Extract frequency codes/schedules and translate abbreviations to plain English."""
    raw_spans: list[str] = []
    freq_parts: list[str] = []
    timing_parts: list[str] = []

    numeric_matches = list(NUMERIC_SCHEDULE_PATTERN.finditer(line_text))
    for m in numeric_matches:
        raw_code = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        raw_spans.append(m.group(0))
        freq_parts.append((raw_code, _translate_numeric_schedule(raw_code)))

    word_matches = list(FREQ_TOKEN_PATTERN.finditer(line_text))
    for m in word_matches:
        key = re.sub(r"\s+", " ", m.group(1).strip().upper())
        raw_spans.append(m.group(0))
        translated = FREQUENCY_TRANSLATIONS.get(key, m.group(1))
        freq_parts.append((m.group(1).strip(), translated))

    timing_matches = list(TIMING_TOKEN_PATTERN.finditer(line_text))
    for m in timing_matches:
        key = re.sub(r"\s+", " ", m.group(1).strip().upper())
        raw_spans.append(m.group(0))
        timing_parts.append((m.group(1).strip(), MEAL_TIMING_TRANSLATIONS.get(key, m.group(1))))

    if not freq_parts and not timing_parts:
        return None, None, False, []

    # Deduplicate while preserving order
    unique_freq_codes = list(dict.fromkeys(code for code, _ in freq_parts))
    unique_freq_english = list(dict.fromkeys(eng for _, eng in freq_parts))
    unique_timing_codes = list(dict.fromkeys(code for code, _ in timing_parts))
    unique_timing_english = list(dict.fromkeys(eng for _, eng in timing_parts))

    # Ambiguous if multiple distinct core frequency instructions appear (e.g., "OD / BD")
    # or only meal timing (AC/PC) is present without how many times per day.
    ambiguous = len(unique_freq_english) > 1 or (len(unique_freq_english) == 0 and len(unique_timing_english) > 0)

    # Check if '?' or 'or' / '/' appears right between frequency tokens
    if len(freq_parts) >= 2 and AMBIGUOUS_SEPARATOR_PATTERN.search(line_text):
        ambiguous = True
    for m in [*numeric_matches, *word_matches, *timing_matches]:
        window = line_text[max(0, m.start() - 2) : min(len(line_text), m.end() + 2)]
        if "?" in window:
            ambiguous = True

    raw_freq = " ".join(unique_freq_codes + unique_timing_codes)
    plain_freq = ", ".join(unique_freq_english + unique_timing_english)
    return raw_freq, plain_freq, ambiguous, raw_spans


def _extract_duration(line_text: str) -> tuple[str | None, list[str]]:
    """Extract duration such as '5 days' or '2 weeks'."""
    match = DURATION_PATTERN.search(line_text)
    if not match:
        return None, []
    num, unit = match.group(1), match.group(2).lower()
    unit_map = {
        "day": "day",
        "days": "days",
        "wk": "week",
        "wks": "weeks",
        "week": "week",
        "weeks": "weeks",
        "mo": "month",
        "mos": "months",
        "month": "month",
        "months": "months",
    }
    normalized_unit = unit_map.get(unit, unit)
    return f"{num} {normalized_unit}", [match.group(0)]


def _extract_candidate_name(line_text: str, spans_to_remove: list[str]) -> str:
    """Isolate the candidate medicine name by stripping boilerplate, dosages, and schedules."""
    cleaned = LEADING_BULLET_PATTERN.sub("", line_text)
    # Strip parenthetical notes like "(for fever/pain)" or "[unclear]" before isolating drug name
    cleaned = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", cleaned)
    # Remove matched dosage/frequency/duration spans FIRST so liquid combos like "15 mg / 5 ml"
    # are stripped before UNIT_DOSE_NOISE_PATTERN removes only "5 ml".
    for span in sorted(spans_to_remove, key=len, reverse=True):
        cleaned = re.sub(re.escape(span), " ", cleaned, flags=re.IGNORECASE)
    cleaned = LIQUID_STRENGTH_PATTERN.sub(" ", cleaned)
    cleaned = COMBO_DOSAGE_PATTERN.sub(" ", cleaned)
    cleaned = DOSAGE_PATTERN.sub(" ", cleaned)
    # Remove quantity+form phrases ("1 tab", "2 caps", "10 ml") and dosage forms ("Tab.")
    cleaned = UNIT_DOSE_NOISE_PATTERN.sub(" ", cleaned)
    cleaned = DOSAGE_FORM_PATTERN.sub(" ", cleaned)
    # Remove common trailing indication/connector phrases after hyphen or 'for ...'
    cleaned = re.sub(r"\bfor\s+[a-zA-Z\s/]+$", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:^|\s)[x×](?:\s|$)", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[-–—:,;?/()]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _match_medicine_fuzzy(
    candidate_name: str,
    dictionary: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Score candidate name against canonical drug names and aliases via rapidfuzz."""
    if not candidate_name:
        return []

    query = candidate_name.lower().strip()
    scored: list[dict[str, Any]] = []
    for entry in dictionary:
        canonical = entry["canonical_name"]
        terms = [canonical, *entry.get("aliases", [])]
        best_term_score = max(float(fuzz.ratio(query, term.lower())) for term in terms)
        scored.append(
            {
                "canonical_name": canonical,
                "score": round(best_term_score, 2),
                "drug_class": entry.get("drug_class", ""),
                "lasa_pairs": entry.get("lasa_pairs", []),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored


def _is_medication_line(
    line_text: str,
    dosage: str | None,
    frequency: str | None,
    duration: str | None,
    top_match_score: float,
) -> bool:
    """Decide whether an OCR line represents a medicine entry vs. header/vitals/footer boilerplate."""
    if NON_MED_LINE_PATTERN.search(line_text):
        return False
    # Ignore pure vitals or standalone date/number lines like "120/80" or "11/12/2026"
    if re.search(r"\b\d{2,3}/\d{2,3}\b", line_text) and not DOSAGE_FORM_PATTERN.search(line_text) and not frequency:
        return False

    has_form_or_bullet = bool(DOSAGE_FORM_PATTERN.search(line_text) or LEADING_BULLET_PATTERN.match(line_text))
    if dosage or frequency or duration:
        return True
    if top_match_score >= 82.0:
        return True
    if has_form_or_bullet and len(line_text.split()) >= 2:
        return True
    return False


def parse_prescription(
    ocr_items: list[dict[str, Any]],
    *,
    dictionary_path: str | Path | None = None,
    db_path: str | Path | None = None,
    allow_external_lookup: bool = False,
    confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
) -> dict[str, list[dict[str, Any]]]:
    """Parse OCR output using a 3-tier medicine resolution pipeline.

    Tier 1: Local SQLite dictionary fuzzy check (>= 82%).
    Tier 2: Optional official NLM RxNorm + openFDA API lookup + SQLite/vector auto-cache
            when OCR confidence >= 0.70 and ``allow_external_lookup=True``.
    Tier 3: Safe offline Amber fallback (never guesses unlisted drugs).
    """
    dictionary = load_drug_dictionary(dictionary_path, db_path=db_path)
    lines = _isolate_rx_zone_and_merge_sublines(_group_ocr_items_into_lines(ocr_items))

    confirmed_medicines: list[dict[str, Any]] = []
    uncertain_items: list[dict[str, Any]] = []

    for line in lines:
        raw_text = line["text"]
        tokens = line.get("primary_tokens", line["tokens"])
        # Evaluate OCR confidence on clinical medicine name/strength/schedule tokens,
        # ignoring leading item numbers ("1.", "4_"), standalone form prefixes ("Tab."),
        # and right-aligned duration multiplier fragments ("X 5", "days").
        clinical_tokens = [
            t for i, t in enumerate(tokens)
            if not (
                (i == 0 and len(tokens) > 1 and re.fullmatch(r"\d+\s*[.)_:]?|[-*•.]", t["text"].strip()))
                or (i <= 1 and len(tokens) > 2 and DOSAGE_FORM_PATTERN.fullmatch(t["text"].strip()))
                or re.fullmatch(r"(?:[x×]\s*\d+|[x×]|days?|weeks?|wks?|months?|mos?)", t["text"].strip(), re.IGNORECASE)
            )
        ] or tokens
        min_conf = round(min(t["confidence"] for t in clinical_tokens), 4)

        dosage, dosage_ambiguous, dosage_spans = _extract_dosage(raw_text)
        freq_raw, freq_plain, freq_ambiguous, freq_spans = _extract_frequency(raw_text)
        duration, duration_spans = _extract_duration(raw_text)

        candidate_name = _extract_candidate_name(
            raw_text,
            [*dosage_spans, *freq_spans, *duration_spans],
        )
        matches = _match_medicine_fuzzy(candidate_name, dictionary)
        # Ensure case-insensitive exact SQLite LOWER(...) match also boosts Tier 1 directly
        if candidate_name and dictionary_path is None:
            sqlite_hit = find_medicine_by_name(candidate_name, db_path=db_path)
            if sqlite_hit and (not matches or matches[0]["canonical_name"].lower() != sqlite_hit["canonical_name"].lower()):
                matches.insert(
                    0,
                    {
                        "canonical_name": sqlite_hit["canonical_name"],
                        "score": 100.0,
                        "drug_class": sqlite_hit.get("drug_class", ""),
                        "lasa_pairs": [],
                    },
                )
        top_match = matches[0] if matches else None
        top_score = top_match["score"] if top_match else 0.0

        if not _is_medication_line(raw_text, dosage, freq_raw, duration, top_score):
            continue

        uncertainty_reasons: list[str] = []
        low_conf_tokens = [t for t in clinical_tokens if t["confidence"] < confidence_threshold]
        if min_conf < confidence_threshold:
            bad_words = ", ".join(f"{t['text']!r} ({t['confidence']:.2f})" for t in low_conf_tokens)
            uncertainty_reasons.append(
                f"Low OCR confidence (< {confidence_threshold:.2f}): {bad_words}"
            )

        # Evaluate drug matching & LASA conflicts (fuzzy match >= 82% required to confirm)
        close_matches = [m for m in matches if m["score"] >= 68.0]
        lasa_candidates: list[dict[str, Any]] = []
        matched_name: str | None = None
        drug_class: str | None = None
        lasa_warning: str | None = None
        verified_via: str | None = None
        is_unlisted = False

        if top_match is None or top_score < 82.0:
            # Tier 2: Optional official RxNorm + openFDA lookup + auto-cache when OCR is clear and not a LASA neighbor
            is_lasa_neighbor = any(
                m["score"] >= 75.0 and bool(m.get("lasa_pairs"))
                for m in close_matches
            )
            official_hit: dict[str, Any] | None = None
            if (
                allow_external_lookup
                and dictionary_path is None
                and min_conf >= confidence_threshold
                and not is_lasa_neighbor
                and candidate_name
            ):
                official_hit = lookup_official_medicine_info(candidate_name)

            if official_hit is not None:
                cached_entry = upsert_medicine_and_monograph(
                    canonical_name=official_hit["canonical_name"],
                    generic_name=official_hit["generic_name"],
                    brand_names=official_hit.get("brand_names", []),
                    aliases=list(dict.fromkeys([candidate_name, *official_hit.get("brand_names", [])])),
                    drug_class=official_hit.get("drug_class", ""),
                    common_strengths=[dosage] if dosage else [],
                    documented_uses=official_hit["documented_uses"],
                    standard_instructions=official_hit["standard_instructions"],
                    key_warnings=official_hit["key_warnings"],
                    source_name=official_hit.get("source_name", "openFDA / RxNorm"),
                    db_path=db_path,
                )
                cache_monograph_in_vector_store(cached_entry)
                dictionary.append({**cached_entry, "lasa_pairs": []})
                matched_name = cached_entry["canonical_name"]
                drug_class = cached_entry["drug_class"]
                top_score = 100.0
                verified_via = cached_entry["source_name"]
            else:
                # Tier 3: Safe offline Amber fallback — never guess unlisted medicines
                is_unlisted = True
                if min_conf >= confidence_threshold:
                    uncertainty_reasons.append(
                        "Read from prescription, but not found in local reference database — confirm purpose and dosage with your doctor or pharmacist."
                    )
                else:
                    uncertainty_reasons.append(
                        f"Unclear or unrecognized medicine name ({candidate_name!r})"
                    )
                lasa_candidates = close_matches[:3]
        else:
            second_match = close_matches[1] if len(close_matches) > 1 else None
            known_lasa = set(top_match.get("lasa_pairs", []))
            close_competing = (
                second_match is not None
                and second_match["score"] >= 75.0
                and (top_score - second_match["score"]) <= 8.0
                and top_score < 100.0
            )
            lasa_partner_close = any(
                m["canonical_name"] in known_lasa and (top_score < 100.0 or min_conf < 0.85)
                for m in matches[1:]
            )
            exact_lasa_borderline = bool(known_lasa) and min_conf < 0.85

            if close_competing or lasa_partner_close or exact_lasa_borderline:
                uncertainty_reasons.append(
                    "Multiple close Look-Alike Sound-Alike (LASA) medicine matches; pharmacist/doctor confirmation required"
                )
                lasa_candidates = [
                    m for m in matches if m["score"] >= 65.0 or m["canonical_name"] in known_lasa
                ][:3]
            else:
                matched_name = top_match["canonical_name"]
                drug_class = top_match["drug_class"]
                if known_lasa:
                    lasa_warning = (
                        f"LASA alert: verify {matched_name} vs. {', '.join(sorted(known_lasa))}"
                    )

        # Infer strength embedded in brand alias (e.g., "Dolo 650" -> "650mg") if dosage omitted
        if dosage is None and matched_name and top_match is not None:
            embedded_strength = re.search(r"\b(\d{2,4})\b", candidate_name)
            if embedded_strength and any(
                embedded_strength.group(1) in str(s)
                for s in [candidate_name]
            ):
                # Only treat embedded number as strength when it matches a known brand strength like 650 or 625
                val = embedded_strength.group(1)
                if val in {"250", "325", "400", "500", "625", "650", "875", "1000"}:
                    dosage = f"{val}mg"

        # Fixed-dose combinations (e.g., Calcium + Vitamin D3) may omit a mg strength
        # when a clear dosage schedule is present and the combination is verified in SQLite.
        if (
            dosage is None
            and matched_name
            and freq_raw is not None
            and ("+" in matched_name or "fixed-dose" in (drug_class or "").lower() or "combination" in (drug_class or "").lower())
        ):
            dosage = "1 capsule (fixed-dose)" if "cap" in raw_text.lower() else "1 tablet (fixed-dose)"

        # Evaluate dosage and frequency completeness/ambiguity
        if dosage is None:
            uncertainty_reasons.append("Missing dosage/strength")
        elif dosage_ambiguous:
            uncertainty_reasons.append(f"Ambiguous dosage ({dosage})")

        if freq_raw is None:
            uncertainty_reasons.append("Missing frequency/schedule")
        elif freq_ambiguous:
            uncertainty_reasons.append(f"Ambiguous frequency ({freq_raw})")

        if uncertainty_reasons:
            uncertain_items.append(
                {
                    "raw_text": raw_text,
                    "candidate_medicine": candidate_name or None,
                    "status": "unlisted" if is_unlisted and min_conf >= confidence_threshold else "uncertain",
                    "possible_matches": [
                        {"name": m["canonical_name"], "score": m["score"]}
                        for m in lasa_candidates
                    ],
                    "dosage": dosage,
                    "frequency": freq_raw,
                    "frequency_plain_english": freq_plain,
                    "duration": duration,
                    "confidence": min_conf,
                    "reasons": uncertainty_reasons,
                    "action_required": "Confirm with prescribing doctor or pharmacist before use.",
                }
            )
        else:
            confirmed_entry: dict[str, Any] = {
                "medicine_name": matched_name,
                "matched_from": candidate_name,
                "match_score": top_score,
                "drug_class": drug_class,
                "dosage": dosage,
                "frequency": freq_raw,
                "frequency_plain_english": freq_plain,
                "duration": duration,
                "confidence": min_conf,
                "raw_text": raw_text,
            }
            if lasa_warning:
                confirmed_entry["lasa_warning"] = lasa_warning
            if verified_via:
                confirmed_entry["verified_via"] = verified_via
            confirmed_medicines.append(confirmed_entry)

    return {
        "confirmed_medicines": confirmed_medicines,
        "uncertain_items_requiring_verification": uncertain_items,
    }
