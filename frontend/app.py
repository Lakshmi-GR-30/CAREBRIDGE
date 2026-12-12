"""CAREBRIDGE AI - Streamlit Frontend Application.

Connects to the FastAPI backend to analyze prescription images/PDFs in memory
(zero PHI storage), display color-coded safety and verification cards, and
provide a grounded follow-up Q&A chat.
"""

from __future__ import annotations

import html
import io
import os
from pathlib import Path
from typing import Any

import httpx
import streamlit as st
from dotenv import load_dotenv
from PIL import Image

load_dotenv()

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT = 120.0

st.set_page_config(
    page_title="CAREBRIDGE AI — Smart Prescription Explainer",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Custom CSS for clean healthcare card styling
st.markdown(
    """
    <style>
    .disclaimer-banner {
        background-color: #E3F2FD;
        border-left: 6px solid #1565C0;
        color: #0D47A1;
        padding: 14px 18px;
        border-radius: 8px;
        margin-bottom: 18px;
        font-size: 0.96rem;
        line-height: 1.45;
    }
    .card-green {
        background-color: #E8F5E9;
        border-left: 6px solid #2E7D32;
        color: #1B5E20;
        padding: 14px 16px;
        border-radius: 8px;
        margin-bottom: 12px;
    }
    .card-amber {
        background-color: #FFF8E1;
        border-left: 6px solid #F9A825;
        color: #5D4037;
        padding: 14px 16px;
        border-radius: 8px;
        margin-bottom: 12px;
    }
    .card-red {
        background-color: #FFEBEE;
        border-left: 6px solid #C62828;
        color: #7F0000;
        padding: 14px 16px;
        border-radius: 8px;
        margin-bottom: 12px;
    }
    .card-title {
        font-weight: 700;
        font-size: 1.04rem;
        margin-bottom: 6px;
    }
    .card-meta {
        font-size: 0.90rem;
        margin-top: 4px;
        line-height: 1.45;
    }
    .pill-badge {
        display: inline-block;
        padding: 2px 9px;
        border-radius: 12px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-left: 6px;
        background: rgba(0, 0, 0, 0.08);
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _esc(value: Any) -> str:
    """Escape dynamic text safely before rendering inside HTML cards."""
    return html.escape(str(value)) if value is not None else ""


def _init_session_state() -> None:
    """Initialize Streamlit session state without persisting any PHI to disk."""
    defaults: dict[str, Any] = {
        "analysis_result": None,
        "uploaded_file_bytes": None,
        "uploaded_file_name": None,
        "uploaded_file_sig": None,
        "chat_history": [],
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _render_uploaded_preview(file_bytes: bytes, filename: str) -> None:
    """Render the uploaded prescription image or PDF pages on the left column."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        try:
            from pdf2image import convert_from_bytes

            poppler_path = os.getenv("POPPLER_PATH") or None
            pages = convert_from_bytes(file_bytes, dpi=150, poppler_path=poppler_path)
            for idx, page in enumerate(pages, start=1):
                st.image(page, caption=f"{filename} — Page {idx}", width="stretch")
        except Exception as exc:
            st.info(f"PDF uploaded (`{filename}`). Preview unavailable ({exc}); analysis still ran in memory.")
    else:
        img = Image.open(io.BytesIO(file_bytes))
        st.image(img, caption=f"Uploaded Prescription ({filename})", width="stretch")


def _analyze_prescription_via_api(file_bytes: bytes, filename: str, mime_type: str) -> dict[str, Any]:
    """Call FastAPI POST /analyze-prescription."""
    files = {"file": (filename, file_bytes, mime_type or "application/octet-stream")}
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        resp = client.post(f"{BACKEND_URL}/analyze-prescription", files=files)
    if resp.status_code != 200:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise RuntimeError(f"Backend returned {resp.status_code}: {detail}")
    return resp.json()


def _ask_followup_via_api(question: str, result: dict[str, Any], history: list[dict[str, str]]) -> dict[str, Any]:
    """Call FastAPI POST /chat grounded in the current prescription context."""
    payload = {
        "question": question,
        "session_id": result.get("session_id"),
        "prescription_context": {
            "confirmed_medicines": result.get("confirmed_medicines", []),
            "uncertain_items_requiring_verification": result.get("uncertain_items_requiring_verification", []),
            "rag_references": result.get("rag_references", []),
            "safety_alerts": result.get("safety_alerts", {}),
        },
        "chat_history": history,
    }
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        resp = client.post(f"{BACKEND_URL}/chat", json=payload)
    if resp.status_code != 200:
        detail = resp.json().get("detail", resp.text) if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise RuntimeError(f"Chat error ({resp.status_code}): {detail}")
    return resp.json()


def _build_pharmacist_questions(uncertain_items: list[dict[str, Any]]) -> list[str]:
    """Generate actionable verification questions for the pharmacist/doctor checklist."""
    questions: list[str] = []
    for item in uncertain_items:
        raw = item.get("raw_text", "this item")
        matches = [m["name"] for m in item.get("possible_matches", []) if m.get("name")]
        reasons_joined = " ".join(item.get("reasons", [])).lower()

        if matches:
            cand_str = " or ".join(matches[:3])
            questions.append(
                f"For '{raw}': Is the prescribed medicine {cand_str}? (Verify spelling and strength.)"
            )
        elif "missing dosage" in reasons_joined or "ambiguous dosage" in reasons_joined:
            questions.append(
                f"For '{raw}': What is the exact strength/dosage (e.g., mg per tablet)?"
            )
        elif "missing frequency" in reasons_joined or "ambiguous frequency" in reasons_joined:
            questions.append(
                f"For '{raw}': How many times per day and at what times (before/after meals) should it be taken?"
            )
        else:
            questions.append(
                f"For '{raw}': Please read and confirm the exact medicine name, strength, and schedule."
            )
    return questions


def _render_safety_cards(safety_alerts: dict[str, Any]) -> None:
    """Render Red status cards for drug-drug interactions and duplicate active ingredients."""
    interactions = safety_alerts.get("interactions", [])
    duplicates = safety_alerts.get("duplicate_ingredients", [])

    st.subheader("🔴 Safety Alerts (Interactions & Duplicates)")
    if not interactions and not duplicates:
        st.success("No known drug-drug interactions or duplicate active ingredients were detected among confirmed medicines.")
        return

    for dup in duplicates:
        st.markdown(
            f"""
            <div class="card-red">
                <div class="card-title">
                    Duplicate Active Ingredient: {_esc(dup.get("generic_name"))}
                    <span class="pill-badge">{_esc(dup.get("severity", "Major"))}</span>
                </div>
                <div class="card-meta">{_esc(dup.get("warning"))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    for alert in interactions:
        st.markdown(
            f"""
            <div class="card-red">
                <div class="card-title">
                    {_esc(alert.get("medicine_1"))} + {_esc(alert.get("medicine_2"))}
                    <span class="pill-badge">{_esc(alert.get("severity"))} Interaction</span>
                </div>
                <div class="card-meta">
                    {_esc(alert.get("explanation"))}<br/>
                    <strong>Source:</strong> {_esc(alert.get("source_name", "Local DDI Reference"))}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_uncertain_cards(uncertain_items: list[dict[str, Any]]) -> None:
    """Render Amber status cards + 'Questions to ask your pharmacist' checklist."""
    st.subheader("🟡 Uncertain Items Requiring Doctor / Pharmacist Confirmation")
    if not uncertain_items:
        st.info("All detected medication lines met confidence (>= 0.70) and completeness checks.")
        return

    for item in uncertain_items:
        reasons = "; ".join(item.get("reasons", [])) or "Requires manual verification"
        matches = item.get("possible_matches", [])
        match_html = ""
        if matches:
            formatted = ", ".join(f"{m['name']} ({m['score']}%)" for m in matches)
            match_html = f"<br/><strong>Close LASA / fuzzy matches (NOT auto-selected):</strong> {_esc(formatted)}"

        conf = item.get("confidence")
        conf_str = f"{float(conf):.2f}" if conf is not None else "N/A"
        st.markdown(
            f"""
            <div class="card-amber">
                <div class="card-title">
                    <code>{_esc(item.get("raw_text"))}</code>
                    <span class="pill-badge">OCR Confidence: {_esc(conf_str)}</span>
                </div>
                <div class="card-meta">
                    <strong>Why flagged:</strong> {_esc(reasons)}
                    {match_html}<br/>
                    <strong>Action:</strong> {_esc(item.get("action_required", "Confirm with doctor or pharmacist."))}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("**Questions to ask your pharmacist:**")
    for idx, question in enumerate(_build_pharmacist_questions(uncertain_items), start=1):
        st.checkbox(question, key=f"pharmacist_q_{idx}")


def _render_confirmed_cards(
    confirmed_medicines: list[dict[str, Any]],
    rag_references: list[dict[str, Any]],
) -> None:
    """Render Green status cards for verified medicines with grounded RAG info & citations."""
    st.subheader("🟢 Verified Medicines & Plain-Language Explanations")
    if not confirmed_medicines:
        st.warning("No medicines could be automatically confirmed. Please review the flagged items above with a pharmacist.")
        return

    ref_by_name = {str(r.get("medicine_name", "")).lower(): r for r in rag_references}

    for med in confirmed_medicines:
        name = med.get("medicine_name", "Unknown")
        dosage = med.get("dosage") or "Not specified"
        schedule = med.get("frequency_plain_english") or med.get("frequency") or "As directed"
        duration = med.get("duration")
        duration_html = f" &bull; <strong>Duration:</strong> {_esc(duration)}" if duration else ""
        conf = med.get("confidence")
        conf_str = f"{float(conf):.2f}" if conf is not None else "N/A"
        ref = ref_by_name.get(str(name).lower())

        lasa_note_html = ""
        if med.get("lasa_warning"):
            lasa_note_html = f"<br/><strong>Verification Note:</strong> {_esc(med['lasa_warning'])}"

        if ref:
            ref_html = (
                f"<br/><strong>Generic / Brands:</strong> {_esc(ref.get('generic_name'))} "
                f"({', '.join(_esc(b) for b in ref.get('brand_names', [])) or 'N/A'})"
                f"<br/><strong>Documented Use:</strong> {_esc(ref.get('documented_uses'))}"
                f"<br/><strong>Standard Instructions:</strong> {_esc(ref.get('standard_instructions'))}"
                f"<br/><strong>Key Warnings:</strong> {_esc(ref.get('key_warnings'))}"
                f"<br/><strong>Source:</strong> <em>{_esc(ref.get('source_name'))}</em>"
            )
        else:
            ref_html = "<br/><em>No local reference monograph found; consult your pharmacist for full details.</em>"

        st.markdown(
            f"""
            <div class="card-green">
                <div class="card-title">
                    {_esc(name)} — {_esc(dosage)}
                    <span class="pill-badge">Confidence: {_esc(conf_str)}</span>
                </div>
                <div class="card-meta">
                    <strong>How to take:</strong> {_esc(schedule)}{duration_html}
                    {lasa_note_html}
                    {ref_html}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    _init_session_state()

    st.title("🩺 CAREBRIDGE AI — Smart Prescription Explainer & Medicine Safety Assistant")

    # 1. Permanent non-diagnostic medical disclaimer banner at the top
    st.markdown(
        """
        <div class="disclaimer-banner">
            <strong>Medical Safety Disclaimer (Non-Diagnostic):</strong>
            CAREBRIDGE AI explains prescription text in plain language and checks for known drug interactions.
            It <strong>never diagnoses diseases, prescribes medicines, or recommends dose changes</strong>.
            Unclear handwriting, low-confidence OCR (&lt; 0.70), and Look-Alike Sound-Alike (LASA) medicines are
            never guessed and must be confirmed with your doctor or pharmacist. Uploaded files are deleted immediately after processing.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 2. File uploader for JPG/PNG/PDF
    uploaded = st.file_uploader(
        "Upload a prescription image (JPG, PNG) or PDF",
        type=["jpg", "jpeg", "png", "pdf"],
        help="Your file is processed in memory and deleted immediately after analysis (no PHI storage).",
    )

    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        file_sig = (uploaded.name, len(raw_bytes))
        if st.session_state.uploaded_file_sig != file_sig:
            st.session_state.uploaded_file_sig = file_sig
            st.session_state.uploaded_file_bytes = raw_bytes
            st.session_state.uploaded_file_name = uploaded.name
            st.session_state.chat_history = []
            with st.spinner("Analyzing prescription (OCR, uncertainty check, RAG lookup, safety check)..."):
                try:
                    st.session_state.analysis_result = _analyze_prescription_via_api(
                        raw_bytes,
                        uploaded.name,
                        uploaded.type,
                    )
                except Exception as exc:
                    st.session_state.analysis_result = None
                    st.error(f"Could not analyze prescription: {exc}")

    result = st.session_state.analysis_result
    if result is not None and st.session_state.uploaded_file_bytes is not None:
        # Privacy confirmation pill
        if result.get("phi_file_deleted"):
            st.caption("🔒 Zero-PHI check: Temporary upload file deleted immediately on server after OCR.")

        # 3. Side-by-side layout: image on the left, structured AI breakdown on the right
        left_col, right_col = st.columns([1, 1.35], gap="large")

        with left_col:
            st.subheader("📄 Uploaded Prescription")
            _render_uploaded_preview(
                st.session_state.uploaded_file_bytes,
                st.session_state.uploaded_file_name or "prescription.png",
            )

        with right_col:
            # 4. Color-coded status cards: Red (safety), Amber (uncertain), Green (verified)
            _render_safety_cards(result.get("safety_alerts", {}))
            st.divider()
            _render_uncertain_cards(result.get("uncertain_items_requiring_verification", []))
            st.divider()
            _render_confirmed_cards(
                result.get("confirmed_medicines", []),
                result.get("rag_references", []),
            )

            with st.expander("View Full AI Grounded Summary", expanded=False):
                st.markdown(result.get("explanation", ""))

        # 5. Follow-up chat box at the bottom
        st.divider()
        st.subheader("💬 Follow-up Questions (Grounded in This Prescription)")
        st.caption(
            "Ask about instructions, warnings, or safety alerts for confirmed medicines. "
            "Diagnostic or prescribing questions are automatically refused."
        )

        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        user_prompt = st.chat_input("Ask a follow-up question about your verified medicines...")
        if user_prompt:
            st.session_state.chat_history.append({"role": "user", "content": user_prompt})
            with st.chat_message("user"):
                st.markdown(user_prompt)

            with st.chat_message("assistant"):
                with st.spinner("Checking grounded references..."):
                    try:
                        reply = _ask_followup_via_api(
                            user_prompt,
                            result,
                            st.session_state.chat_history[:-1],
                        )
                        answer_text = reply["answer"]
                        if reply.get("refused"):
                            st.warning(answer_text)
                        else:
                            st.markdown(answer_text)
                        st.session_state.chat_history.append(
                            {"role": "assistant", "content": answer_text}
                        )
                    except Exception as exc:
                        err_msg = f"Unable to process follow-up question: {exc}"
                        st.error(err_msg)
                        st.session_state.chat_history.append(
                            {"role": "assistant", "content": err_msg}
                        )
    else:
        st.info("Upload a prescription image or PDF above to see verified explanations, uncertainty alerts, and drug safety checks.")


if __name__ == "__main__":
    main()
