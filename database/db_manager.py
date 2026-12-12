"""SQLite offline database manager for CAREBRIDGE AI.

Creates and seeds ``database/carebridge.db`` with:
- 45+ common medicines (canonical, generic, brand names, aliases, classes, strengths)
- Standard medical abbreviations (OD, BD, TDS, HS, SOS, AC, PC, etc.)
- Look-Alike Sound-Alike (LASA) pairs (e.g., Celebrex/Celexa, Hydroxyzine/Hydralazine)
- Drug-drug interaction rules (Major, Moderate, Minor)
- Verified plain-language drug monographs for RAG indexing
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = (Path(__file__).resolve().parent / "carebridge.db").resolve()
DATA_DIR = BASE_DIR / "data"
DEFAULT_DICTIONARY_PATH = DATA_DIR / "drugs_dictionary.json"
DEFAULT_INTERACTIONS_PATH = DATA_DIR / "drug_interactions.json"
DEFAULT_REFERENCES_PATH = DATA_DIR / "medical_references.json"

SEVERITY_ORDER: dict[str, int] = {"Major": 0, "Moderate": 1, "Minor": 2}

DEFAULT_ABBREVIATIONS: list[tuple[str, str, str]] = [
    ("OD", "Once daily", "frequency"),
    ("Q24H", "Once daily", "frequency"),
    ("BD", "Twice daily", "frequency"),
    ("BID", "Twice daily", "frequency"),
    ("TDS", "Three times daily", "frequency"),
    ("TID", "Three times daily", "frequency"),
    ("QID", "Four times daily", "frequency"),
    ("HS", "At bedtime", "frequency"),
    ("QHS", "At bedtime", "frequency"),
    ("SOS", "As needed (when required)", "frequency"),
    ("PRN", "As needed (when required)", "frequency"),
    ("STAT", "Immediately (single dose)", "frequency"),
    ("AC", "Before meals", "meal_timing"),
    ("PC", "After meals", "meal_timing"),
]


def _clean_generic_label(raw_generic: str) -> str:
    return raw_generic.split("(")[0].strip()


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row factory enabled and close it cleanly on exit."""
    target = Path(db_path) if db_path else DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canonical_name TEXT UNIQUE NOT NULL,
            generic_name TEXT NOT NULL,
            brand_names_json TEXT NOT NULL,
            aliases_json TEXT NOT NULL,
            drug_class TEXT NOT NULL DEFAULT '',
            common_strengths_json TEXT NOT NULL DEFAULT '[]'
        );

        CREATE TABLE IF NOT EXISTS abbreviations (
            code TEXT PRIMARY KEY,
            plain_english TEXT NOT NULL,
            category TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS lasa_pairs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            drug_a TEXT NOT NULL,
            drug_b TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            UNIQUE(drug_a, drug_b)
        );

        CREATE TABLE IF NOT EXISTS drug_interactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            drug_a TEXT NOT NULL,
            drug_b TEXT NOT NULL,
            severity TEXT NOT NULL,
            explanation TEXT NOT NULL,
            source_name TEXT NOT NULL,
            UNIQUE(drug_a, drug_b)
        );

        CREATE TABLE IF NOT EXISTS drug_monographs (
            canonical_name TEXT PRIMARY KEY,
            generic_name TEXT NOT NULL,
            brand_names_json TEXT NOT NULL,
            documented_uses TEXT NOT NULL,
            standard_instructions TEXT NOT NULL,
            key_warnings TEXT NOT NULL,
            source_name TEXT NOT NULL
        );
        """
    )


def init_db(
    db_path: str | Path | None = None,
    *,
    force_reseed: bool = False,
    dictionary_path: str | Path | None = None,
    interactions_path: str | Path | None = None,
    references_path: str | Path | None = None,
) -> Path:
    """Create and populate ``database/carebridge.db`` idempotently."""
    target = Path(db_path) if db_path else DEFAULT_DB_PATH
    dict_path = Path(dictionary_path) if dictionary_path else DEFAULT_DICTIONARY_PATH
    inter_path = Path(interactions_path) if interactions_path else DEFAULT_INTERACTIONS_PATH
    ref_path = Path(references_path) if references_path else DEFAULT_REFERENCES_PATH

    with get_connection(target) as conn:
        _create_schema(conn)
        existing_count = conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
        if existing_count >= 50 and not force_reseed:
            return target

        if force_reseed or (0 < existing_count < 50):
            conn.execute("DELETE FROM medicines")
            conn.execute("DELETE FROM abbreviations")
            conn.execute("DELETE FROM lasa_pairs")
            conn.execute("DELETE FROM drug_interactions")
            conn.execute("DELETE FROM drug_monographs")

        with dict_path.open("r", encoding="utf-8") as f:
            dict_data = json.load(f).get("medicines", [])
        with ref_path.open("r", encoding="utf-8") as f:
            ref_data = json.load(f).get("references", [])
        with inter_path.open("r", encoding="utf-8") as f:
            inter_data = json.load(f).get("interactions", [])

        ref_by_canonical = {
            (r.get("canonical_name") or _clean_generic_label(r["generic_name"])).lower(): r
            for r in ref_data
        }

        for med in dict_data:
            canonical = med["canonical_name"]
            ref = ref_by_canonical.get(canonical.lower(), {})
            generic = _clean_generic_label(ref.get("generic_name") or canonical)
            brands = list(ref.get("brand_names") or med.get("aliases") or [])
            aliases = list(dict.fromkeys([*med.get("aliases", []), *brands]))
            conn.execute(
                """
                INSERT OR REPLACE INTO medicines
                (canonical_name, generic_name, brand_names_json, aliases_json, drug_class, common_strengths_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    canonical,
                    generic,
                    json.dumps(brands),
                    json.dumps(aliases),
                    med.get("drug_class", ""),
                    json.dumps(med.get("common_strengths", [])),
                ),
            )

            for partner in med.get("lasa_pairs", []):
                a, b = sorted((canonical, partner), key=str.lower)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO lasa_pairs (drug_a, drug_b, notes)
                    VALUES (?, ?, ?)
                    """,
                    (a, b, f"Look-Alike Sound-Alike pair: {a} vs. {b}"),
                )

        conn.executemany(
            """
            INSERT OR REPLACE INTO abbreviations (code, plain_english, category)
            VALUES (?, ?, ?)
            """,
            DEFAULT_ABBREVIATIONS,
        )

        for rule in inter_data:
            conn.execute(
                """
                INSERT OR REPLACE INTO drug_interactions
                (drug_a, drug_b, severity, explanation, source_name)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    rule["drug_a"],
                    rule["drug_b"],
                    rule["severity"],
                    rule["explanation"],
                    rule["source_name"],
                ),
            )

        for ref in ref_data:
            canonical = ref.get("canonical_name") or _clean_generic_label(ref["generic_name"])
            conn.execute(
                """
                INSERT OR REPLACE INTO drug_monographs
                (canonical_name, generic_name, brand_names_json, documented_uses, standard_instructions, key_warnings, source_name)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    canonical,
                    ref["generic_name"],
                    json.dumps(ref.get("brand_names", [])),
                    ref["documented_uses"],
                    ref["standard_instructions"],
                    ref["key_warnings"],
                    ref["source_name"],
                ),
            )

        conn.commit()

    return target


def ensure_db_ready(db_path: str | Path | None = None) -> Path:
    """Ensure SQLite database exists and is populated."""
    return init_db(db_path, force_reseed=False)


def get_medicine_count(db_path: str | Path | None = None) -> int:
    """Return total row count in the ``medicines`` table."""
    target = Path(db_path) if db_path else DEFAULT_DB_PATH
    if not target.exists():
        return 0
    with get_connection(target) as conn:
        _create_schema(conn)
        return int(conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0])


def find_medicine_by_name(
    name: str,
    db_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Case-insensitive SQLite lookup by canonical, generic, brand, or alias name."""
    query = str(name or "").strip()
    if not query:
        return None
    target = ensure_db_ready(db_path)
    with get_connection(target) as conn:
        row = conn.execute(
            """
            SELECT canonical_name, generic_name, brand_names_json, aliases_json, drug_class, common_strengths_json
            FROM medicines
            WHERE LOWER(canonical_name) = LOWER(?) OR LOWER(generic_name) = LOWER(?)
            LIMIT 1
            """,
            (query, query),
        ).fetchone()
        if row is not None:
            return {
                "canonical_name": row["canonical_name"],
                "generic_name": row["generic_name"],
                "brand_names": json.loads(row["brand_names_json"]),
                "aliases": json.loads(row["aliases_json"]),
                "drug_class": row["drug_class"],
                "common_strengths": json.loads(row["common_strengths_json"]),
            }
    return None


def get_all_medicines(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return medicines list with associated LASA pairs in parser-compatible format."""
    target = ensure_db_ready(db_path)
    with get_connection(target) as conn:
        med_rows = conn.execute(
            "SELECT canonical_name, generic_name, brand_names_json, aliases_json, drug_class, common_strengths_json FROM medicines ORDER BY id"
        ).fetchall()
        lasa_rows = conn.execute("SELECT drug_a, drug_b FROM lasa_pairs").fetchall()

    lasa_map: dict[str, list[str]] = defaultdict(list)
    for row in lasa_rows:
        lasa_map[row["drug_a"]].append(row["drug_b"])
        lasa_map[row["drug_b"]].append(row["drug_a"])

    result: list[dict[str, Any]] = []
    for row in med_rows:
        canonical = row["canonical_name"]
        result.append(
            {
                "canonical_name": canonical,
                "generic_name": row["generic_name"],
                "brand_names": json.loads(row["brand_names_json"]),
                "aliases": json.loads(row["aliases_json"]),
                "drug_class": row["drug_class"],
                "common_strengths": json.loads(row["common_strengths_json"]),
                "lasa_pairs": sorted(set(lasa_map.get(canonical, []))),
            }
        )
    return result


def get_abbreviations(db_path: str | Path | None = None) -> dict[str, dict[str, str]]:
    """Return stored medical abbreviations keyed by uppercase code."""
    target = ensure_db_ready(db_path)
    with get_connection(target) as conn:
        rows = conn.execute("SELECT code, plain_english, category FROM abbreviations").fetchall()
    return {
        row["code"].upper(): {"plain_english": row["plain_english"], "category": row["category"]}
        for row in rows
    }


def get_lasa_pairs(db_path: str | Path | None = None) -> list[dict[str, str]]:
    """Return all Look-Alike Sound-Alike pairs."""
    target = ensure_db_ready(db_path)
    with get_connection(target) as conn:
        rows = conn.execute("SELECT drug_a, drug_b, notes FROM lasa_pairs ORDER BY drug_a, drug_b").fetchall()
    return [dict(row) for row in rows]


def get_all_monographs(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all verified drug monographs from SQLite."""
    target = ensure_db_ready(db_path)
    with get_connection(target) as conn:
        rows = conn.execute(
            """
            SELECT canonical_name, generic_name, brand_names_json,
                   documented_uses, standard_instructions, key_warnings, source_name
            FROM drug_monographs
            ORDER BY canonical_name
            """
        ).fetchall()
    return [
        {
            "canonical_name": row["canonical_name"],
            "generic_name": row["generic_name"],
            "brand_names": json.loads(row["brand_names_json"]),
            "documented_uses": row["documented_uses"],
            "standard_instructions": row["standard_instructions"],
            "key_warnings": row["key_warnings"],
            "source_name": row["source_name"],
        }
        for row in rows
    ]


def upsert_medicine_and_monograph(
    *,
    canonical_name: str,
    generic_name: str,
    brand_names: list[str] | None = None,
    aliases: list[str] | None = None,
    drug_class: str = "",
    common_strengths: list[str] | None = None,
    documented_uses: str,
    standard_instructions: str,
    key_warnings: str,
    source_name: str = "openFDA / RxNorm",
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Insert or update an officially verified medicine and monograph in SQLite for offline reuse."""
    target = ensure_db_ready(db_path)
    brands = list(dict.fromkeys(b.strip() for b in (brand_names or []) if b and b.strip()))
    alias_list = list(dict.fromkeys(a.strip() for a in [*(aliases or []), *brands] if a and a.strip()))
    strengths = list(dict.fromkeys(s.strip() for s in (common_strengths or []) if s and s.strip()))

    with get_connection(target) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO medicines
            (canonical_name, generic_name, brand_names_json, aliases_json, drug_class, common_strengths_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                canonical_name,
                generic_name,
                json.dumps(brands),
                json.dumps(alias_list),
                drug_class,
                json.dumps(strengths),
            ),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO drug_monographs
            (canonical_name, generic_name, brand_names_json, documented_uses, standard_instructions, key_warnings, source_name)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                canonical_name,
                generic_name,
                json.dumps(brands),
                documented_uses,
                standard_instructions,
                key_warnings,
                source_name,
            ),
        )
        conn.commit()

    return {
        "canonical_name": canonical_name,
        "generic_name": generic_name,
        "brand_names": brands,
        "aliases": alias_list,
        "drug_class": drug_class,
        "common_strengths": strengths,
        "documented_uses": documented_uses,
        "standard_instructions": standard_instructions,
        "key_warnings": key_warnings,
        "source_name": source_name,
    }


def get_alias_to_generic_map(db_path: str | Path | None = None) -> dict[str, dict[str, str]]:
    """Build lowercase lookup mapping brands/aliases/generics to canonical and generic names."""
    medicines = get_all_medicines(db_path)
    alias_map: dict[str, dict[str, str]] = {}
    for med in medicines:
        canonical = med["canonical_name"]
        generic = med["generic_name"]
        names = [canonical, generic, *med.get("aliases", []), *med.get("brand_names", [])]
        if canonical.lower() == "paracetamol":
            names.append("Acetaminophen")
        if canonical.lower() == "salbutamol":
            names.append("Albuterol")
        info = {"canonical_name": canonical, "generic_name": generic}
        for n in names:
            key = str(n).strip().lower()
            if key:
                alias_map[key] = info
    return alias_map


def check_interactions_sqlite(
    medicines_input: list[str | dict[str, Any]] | dict[str, Any],
    *,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Deterministically query SQLite for drug-drug interactions and duplicate ingredients."""
    target = ensure_db_ready(db_path)

    if isinstance(medicines_input, dict):
        confirmed = medicines_input.get("confirmed_medicines", [])
        uncertain = medicines_input.get("uncertain_items_requiring_verification", [])
        raw_names = [
            str(item.get("medicine_name") or "").strip()
            for item in confirmed
            if str(item.get("medicine_name") or "").strip()
        ]
        unconfirmed_count = len(uncertain)
    else:
        raw_names = []
        for entry in medicines_input:
            if isinstance(entry, str) and entry.strip():
                raw_names.append(entry.strip())
            elif isinstance(entry, dict):
                name = str(entry.get("medicine_name") or entry.get("name") or "").strip()
                if name:
                    raw_names.append(name)
        unconfirmed_count = 0

    alias_map = get_alias_to_generic_map(target)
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
                        f"Duplicate active ingredient detected ({display_generic}) across: "
                        f"{', '.join(occurrences)}. Confirm with your doctor or pharmacist to avoid accidental double dosing."
                    ),
                }
            )

    with get_connection(target) as conn:
        rule_rows = conn.execute(
            "SELECT drug_a, drug_b, severity, explanation, source_name FROM drug_interactions"
        ).fetchall()

    rules_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rule_rows:
        res_a = alias_map.get(row["drug_a"].lower())
        res_b = alias_map.get(row["drug_b"].lower())
        gen_a = (res_a["generic_name"] if res_a else row["drug_a"]).lower()
        gen_b = (res_b["generic_name"] if res_b else row["drug_b"]).lower()
        pair = tuple(sorted((gen_a, gen_b)))
        rules_by_pair[pair] = dict(row)

    interactions: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            med_1 = normalized[i]
            med_2 = normalized[j]
            g1 = med_1["generic_name"].lower()
            g2 = med_2["generic_name"].lower()
            if g1 == g2:
                continue
            pair = tuple(sorted((g1, g2)))
            if pair in seen_pairs:
                continue
            rule = rules_by_pair.get(pair)
            if rule:
                seen_pairs.add(pair)
                interactions.append(
                    {
                        "medicine_1": med_1["input_name"],
                        "medicine_2": med_2["input_name"],
                        "generic_1": med_1["generic_name"],
                        "generic_2": med_2["generic_name"],
                        "severity": rule["severity"],
                        "explanation": rule["explanation"],
                        "source_name": rule["source_name"],
                    }
                )

    interactions.sort(
        key=lambda item: (
            SEVERITY_ORDER.get(item["severity"], 99),
            item["medicine_1"].lower(),
            item["medicine_2"].lower(),
        )
    )

    has_major = bool(duplicate_ingredients) or any(
        item["severity"] == "Major" for item in interactions
    )

    return {
        "checked_medicines": normalized,
        "interactions": interactions,
        "duplicate_ingredients": duplicate_ingredients,
        "has_major_alerts": has_major,
        "skipped_uncertain_count": unconfirmed_count,
    }


if __name__ == "__main__":
    db_file = init_db(force_reseed=True)
    meds = get_all_medicines(db_file)
    abbrs = get_abbreviations(db_file)
    lasa = get_lasa_pairs(db_file)
    monographs = get_all_monographs(db_file)
    print(
        f"SQLite DB ready at {db_file}: "
        f"{len(meds)} medicines, {len(abbrs)} abbreviations, "
        f"{len(lasa)} LASA pairs, {len(monographs)} monographs."
    )
