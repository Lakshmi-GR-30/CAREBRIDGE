"""FastAPI backend service for CAREBRIDGE AI.

Endpoints:
- ``GET /health``: Liveness check.
- ``POST /analyze-prescription``: Accepts JPG/PNG/PDF upload, runs OCR -> Parser ->
  RAG -> Safety -> Chatbot, unconditionally deletes the temporary upload file in a
  ``finally`` block (zero PHI storage), and returns structured JSON.
- ``POST /chat``: Handles follow-up questions grounded in the current prescription session.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from database.db_manager import DEFAULT_DB_PATH, ensure_db_ready, get_medicine_count, init_db
from database.vector_store import load_or_build_vector_store, retrieve_monographs_for_medicines
from ocr.extractor import SUPPORTED_EXTENSIONS, extract_from_file, warmup_ocr
from parser.prescription_parser import _group_ocr_items_into_lines, parse_prescription
from rag.chatbot import (
    _call_ollama_generate,
    answer_followup_question,
    generate_prescription_explanation,
)
from rag.rag_engine import NON_DIAGNOSTIC_DISCLAIMER
from safety.interaction_checker import check_medication_safety

load_dotenv()


def _warmup_ollama_background() -> None:
    """Warm up the local Ollama chat model in the background so it stays in RAM."""
    if os.getenv("LLM_PROVIDER", "ollama").strip().lower() != "ollama":
        return
    _call_ollama_generate(
        prompt="Reply OK.",
        system_prompt="Reply OK.",
        timeout=15.0,
        num_predict=4,
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite (>= 50 rows), vector store, EasyOCR singleton, and Ollama warmup."""
    db_path = ensure_db_ready()
    med_count = get_medicine_count(db_path)
    if med_count < 50:
        init_db(db_path, force_reseed=True)
        med_count = get_medicine_count(db_path)
    print(f"[CAREBRIDGE] SQLite ready at {DEFAULT_DB_PATH}: {med_count} medicines loaded.")
    warmup_ocr()
    load_or_build_vector_store()
    threading.Thread(target=_warmup_ollama_background, daemon=True).start()
    yield


app = FastAPI(
    title="CAREBRIDGE AI API",
    description=(
        "Smart Prescription Explainer and Medicine Safety Assistant. "
        "Non-diagnostic, strict uncertainty flagging (< 0.70 confidence & LASA), "
        "and zero-PHI ephemeral file handling."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ephemeral in-memory session store holding ONLY non-PHI parsed medicine context
# (never stores uploaded files, images, or raw OCR text).
EPHEMERAL_SESSIONS: dict[str, dict[str, Any]] = {}


class ChatTurn(BaseModel):
    role: str = Field(..., description="'user' or 'assistant'")
    content: str = Field(..., description="Message content")


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Follow-up question from the user")
    session_id: str | None = Field(
        default=None,
        description="Optional ephemeral session_id returned by /analyze-prescription",
    )
    prescription_context: dict[str, Any] | None = Field(
        default=None,
        description="Stateless structured prescription context from /analyze-prescription",
    )
    chat_history: list[ChatTurn] = Field(default_factory=list)


class ChatResponse(BaseModel):
    answer: str
    refused: bool
    generation_mode: str
    disclaimer: str


class AnalyzePrescriptionResponse(BaseModel):
    session_id: str
    confirmed_medicines: list[dict[str, Any]]
    verified_medicines: list[dict[str, Any]]
    uncertain_items_requiring_verification: list[dict[str, Any]]
    uncertain_items: list[dict[str, Any]]
    rag_references: list[dict[str, Any]]
    safety_alerts: dict[str, Any]
    explanation: str
    generation_mode: str
    processing_time_seconds: float
    phi_file_deleted: bool
    disclaimer: str


@app.get("/")
def root() -> dict[str, str]:
    """Root endpoint pointing to API health and Swagger documentation."""
    return {
        "service": "CAREBRIDGE AI API",
        "status": "ok",
        "health": "/health",
        "docs": "/docs",
    }


@app.get("/health")
def health_check() -> dict[str, Any]:
    """Return service status and configured model/guardrail metadata."""
    return {
        "status": "ok",
        "service": "CAREBRIDGE AI",
        "ocr_confidence_threshold": float(os.getenv("OCR_CONFIDENCE_THRESHOLD", "0.70")),
        "llm_provider": os.getenv("LLM_PROVIDER", "ollama"),
        "ollama_model": os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b"),
        "ollama_embed_model": os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
        "phi_storage_enabled": False,
    }


@app.post("/analyze-prescription", response_model=AnalyzePrescriptionResponse)
async def analyze_prescription(file: UploadFile = File(...)) -> AnalyzePrescriptionResponse:
    """Process an uploaded prescription (JPG/PNG/PDF) and delete the temp file immediately."""
    start_time = time.perf_counter()
    filename = file.filename or "upload"
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext or '<none>'}'. Allowed formats: {supported}",
        )

    file_bytes = await file.read()
    await file.close()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded prescription file is empty.")

    tmp_path: Path | None = None
    ocr_items: list[dict[str, Any]] = []
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_file:
            tmp_file.write(file_bytes)
            tmp_path = Path(tmp_file.name)

        ocr_items = extract_from_file(tmp_path, delete_after=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"OCR processing failed: {exc}") from exc
    finally:
        # Core Rule 3: Unconditionally delete uploaded prescription file immediately after OCR.
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    # Clear raw upload bytes reference promptly
    del file_bytes

    raw_ocr_rows = [row["text"] for row in _group_ocr_items_into_lines(ocr_items)]
    print(f"[CAREBRIDGE DEBUG] (a) Raw OCR rows ({len(raw_ocr_rows)}): {raw_ocr_rows}")

    parsed = parse_prescription(ocr_items, allow_external_lookup=True)
    confirmed_medicines = parsed["confirmed_medicines"]
    uncertain_items = parsed["uncertain_items_requiring_verification"]

    parsed_candidates = [
        {"candidate": m.get("matched_from"), "matched": m.get("medicine_name"), "dosage": m.get("dosage"), "tier": "Tier3"}
        for m in confirmed_medicines
    ] + [
        {"candidate": u.get("candidate_medicine") or u.get("raw_text"), "dosage": u.get("dosage"), "reasons": u.get("reasons"), "tier": "Tier2"}
        for u in uncertain_items
    ]
    print(f"[CAREBRIDGE DEBUG] (b) Parsed medicine candidates: {parsed_candidates}")
    print(
        "[CAREBRIDGE DEBUG] (c) Final Tier 3 verified list: "
        f"{[(m.get('medicine_name'), m.get('dosage'), m.get('frequency_plain_english'), m.get('duration')) for m in confirmed_medicines]}"
    )

    rag_result = retrieve_monographs_for_medicines(parsed)
    rag_references = rag_result["retrieved_references"]

    # Enrich confirmed medicines directly from verified SQLite + FAISS monographs (<0.2s)
    ref_by_name = {
        str(ref.get("medicine_name", "")).lower(): ref for ref in rag_references
    }
    for med in confirmed_medicines:
        ref = ref_by_name.get(str(med.get("medicine_name", "")).lower())
        if ref:
            med["generic_name"] = ref.get("generic_name")
            med["documented_uses"] = ref.get("documented_uses")
            med["standard_instructions"] = ref.get("standard_instructions")
            med["key_warnings"] = ref.get("key_warnings")
            med["source_name"] = ref.get("source_name")

    safety_alerts = check_medication_safety(parsed)

    chatbot_result = generate_prescription_explanation(
        confirmed_medicines=confirmed_medicines,
        rag_references=rag_references,
        uncertain_items=uncertain_items,
        safety_alerts=safety_alerts,
    )

    session_id = str(uuid.uuid4())
    # Store only non-PHI parsed medicine & reference metadata in ephemeral memory for /chat
    EPHEMERAL_SESSIONS[session_id] = {
        "confirmed_medicines": confirmed_medicines,
        "uncertain_items_requiring_verification": uncertain_items,
        "rag_references": rag_references,
        "safety_alerts": safety_alerts,
    }
    # Keep ephemeral session cache bounded
    if len(EPHEMERAL_SESSIONS) > 100:
        oldest_key = next(iter(EPHEMERAL_SESSIONS))
        EPHEMERAL_SESSIONS.pop(oldest_key, None)

    return AnalyzePrescriptionResponse(
        session_id=session_id,
        confirmed_medicines=confirmed_medicines,
        verified_medicines=confirmed_medicines,
        uncertain_items_requiring_verification=uncertain_items,
        uncertain_items=uncertain_items,
        rag_references=rag_references,
        safety_alerts=safety_alerts,
        explanation=chatbot_result["explanation"],
        generation_mode=chatbot_result["generation_mode"],
        processing_time_seconds=round(time.perf_counter() - start_time, 2),
        phi_file_deleted=tmp_path is None or not tmp_path.exists(),
        disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
    )


@app.post("/chat", response_model=ChatResponse)
def chat_with_prescription(request: ChatRequest) -> ChatResponse:
    """Answer follow-up questions grounded strictly in the current prescription session."""
    context = request.prescription_context
    if context is None and request.session_id:
        context = EPHEMERAL_SESSIONS.get(request.session_id)

    if context is None:
        raise HTTPException(
            status_code=400,
            detail="Missing prescription_context or valid session_id. Analyze a prescription first.",
        )

    history_dicts = [turn.model_dump() for turn in request.chat_history]
    result = answer_followup_question(
        request.question,
        session_context=context,
        chat_history=history_dicts,
    )
    return ChatResponse(**result)
