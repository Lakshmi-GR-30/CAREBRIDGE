# CAREBRIDGE AI

**Offline Prescription Literacy & Medicine Safety Assistant**

CAREBRIDGE AI transforms uploaded JPG, PNG, and PDF prescriptions into clear, patient-friendly medication schedules, screens confirmed drugs for interactions and duplicate active ingredients, and isolates low-confidence or Look-Alike Sound-Alike (LASA) ambiguities instead of guessing. Designed to run locally on CPU with Ollama, OpenCV, EasyOCR, and SQLite with zero persistent patient data storage.

> **Informational Only:** CAREBRIDGE AI explains medicines already written on a prescription for educational support. It never diagnoses medical conditions, prescribes treatments, or replaces a doctor or licensed pharmacist.

---

## Key Features & Safety Architecture

CAREBRIDGE AI presents extracted results in four prioritized clinical safety tiers:

1. **Tier 1 — Safety & Drug Interaction Alerts (`safety/interaction_checker.py`)**
   - Screens confirmed medicines deterministically against SQLite interaction rules (`Major`, `Moderate`, `Minor`) and detects duplicate active ingredients hidden across different brand names.
2. **Tier 2 — Strict Verification Gate (`parser/prescription_parser.py`)**
   - Enforces a `0.70` minimum OCR confidence threshold on clinical tokens, detects LASA pairs (e.g., *Celebrex / Celexa*, *Hydroxyzine / Hydralazine*), and flags missing/ambiguous dosages or unrecognized medicines in an interactive pharmacist checklist—**never guessing unclear entries**.
3. **Tier 3 — Verified Medicines & Daily Schedule (`frontend/src/components/VerifiedMedicines.jsx`)**
   - Translates abbreviations (`OD`, `BD`, `TDS`, `QID`, `HS`, `SOS`, `AC`, `PC`, `1-0-1`) into Morning / Afternoon / Night and meal-timing cards backed by offline drug monographs (`database/carebridge.db`).
4. **Tier 4 — Grounded Follow-Up Q&A (`rag/chatbot.py`)**
   - Answers follow-up questions strictly from verified medicines and safety alerts via local Ollama (`qwen2.5:1.5b`) and refuses diagnostic or dose-changing prompts.

### Zero-PHI Ephemeral Privacy
- Uploaded prescription files are read into a temporary file solely for in-memory OpenCV + EasyOCR processing and **unconditionally deleted inside a `finally` block** (`phi_file_deleted: true`).
- Ephemeral Q&A sessions retain only parsed medicine names/references—never uploaded images, PDFs, or raw patient identifiers.

---

## Architecture & Pipeline

- **OCR Preprocessing & Extraction (`ocr/extractor.py`)**
  - Downscales images wider than `1024px`, extracts the OpenCV Red channel (`cv2.split`) with CLAHE contrast enhancement for blue/faded ink clarity, deskews text lines, and runs a startup-warmed `EasyOCR` English singleton (`batch_size=8`).
- **3-Tier Medicine Resolution (`parser/prescription_parser.py`, `parser/external_lookup.py`)**
  - Isolates the `Rx`–`Advice:` zone cleanly (starting at `Rx`/`Px`/`R` or the first numbered/dosage line `1.`, `Tab.`, `Cap.`, `Syrup`, `Syp.`, `Inj.`), merges indented schedule sub-lines, and matches against SQLite + `rapidfuzz` (`>= 82%`).
  - Optional online fallback via NLM RxNorm & openFDA (`allow_external_lookup=True`) auto-caches verified official entries into SQLite for future offline use, or places unlisted offline entries cleanly into Tier 2 Amber verification.
- **Offline Knowledge Stores (`database/db_manager.py`, `database/vector_store.py`)**
  - `database/carebridge.db`: SQLite store auto-seeded at startup with 222 medicines, medical abbreviations, LASA pairs, drug-drug interaction rules, and plain-language monographs.
  - `database/faiss_index/`: Local vector store built using Ollama `nomic-embed-text` (with persisted NumPy L2 fallback).
- **Red Noir React Frontend (`frontend/`)**
  - Vite + React + Tailwind UI featuring drag-and-drop upload, camera capture modal (`<dialog>`), zoomable Visual Proof Viewer, color-coded triage tiers, and grounded chat (`http://localhost:5173`).

---

## Project Structure

```text
├── backend/
│   └── main.py                  # FastAPI server (/health, /analyze-prescription, /chat)
├── ocr/
│   └── extractor.py             # OpenCV preprocessing, PDF rasterization, EasyOCR singleton
├── parser/
│   ├── prescription_parser.py   # Rx zone cropping, sub-line merging, LASA & confidence gating
│   └── external_lookup.py       # Optional NLM RxNorm + openFDA lookup for rare drugs
├── database/
│   ├── db_manager.py            # SQLite schema, startup auto-seed, interaction & drug queries
│   ├── vector_store.py          # Ollama nomic-embed-text / FAISS / NumPy L2 monograph index
│   ├── carebridge.db            # Seeded offline SQLite database
│   └── faiss_index/             # Prebuilt local monograph vector index
├── data/
│   ├── drugs_dictionary.json    # Canonical medicines, brands, aliases, LASA pairs
│   ├── drug_interactions.json   # Severity-rated DDI rules
│   └── medical_references.json  # Plain-language monograph references
├── rag/
│   ├── chatbot.py               # Grounded Ollama summary & safety-guardrailed Q&A
│   └── rag_engine.py            # Shared disclaimer and RAG helpers
├── safety/
│   └── interaction_checker.py   # Deterministic interaction & duplicate ingredient screener
├── frontend/
│   ├── src/App.jsx              # Red Noir React application & state orchestration
│   ├── src/components/          # Navbar, HeroLanding, Viewer, SafetyAlerts, Checklist, Chat
│   └── package.json             # Vite + React + Tailwind + Lucide icons
├── tests/                       # Unit & integration tests (OCR, parser, DB, RAG, FastAPI)
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment template
└── start_carebridge.bat         # Windows one-click launcher (Ollama + Backend + Frontend)
```

---

## Local Setup & Running

### Prerequisites
- Python `3.11+`
- Node.js `18+` and npm
- [Ollama](https://ollama.com/) installed locally
- *(Optional for PDF testing on Windows)* Poppler (`POPPLER_PATH`) or PyMuPDF

### 1. Pull Required Local Ollama Models
Only two Ollama models are needed:
```bash
ollama pull qwen2.5:1.5b
ollama pull nomic-embed-text
```

### 2. Configure Python Backend & Offline Databases
```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

Create `.env` in the repository root configured for local Ollama inference:
```env
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:1.5b
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_TIMEOUT_SECONDS=10.0
OCR_CONFIDENCE_THRESHOLD=0.70
DELETE_UPLOADS_IMMEDIATELY=true
```

Initialize SQLite and build the local vector index (optional—also auto-checked on FastAPI startup):
```bash
python -m database.db_manager
python -m database.vector_store
```

### 3. Install Frontend Dependencies
```bash
npm --prefix frontend install
```

### 4. Start the Application
Run in separate terminals (or double-click `start_carebridge.bat` on Windows):

```bash
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — React Frontend (http://localhost:5173)
npm --prefix frontend run dev -- --port 5173
```

Open **http://localhost:5173** in your browser. Swagger API docs are available at **http://127.0.0.1:8000/docs**.

---

## API Endpoints

- `GET /health` — Service status, configured Ollama models, OCR threshold (`0.70`), and `phi_storage_enabled: false`.
- `POST /analyze-prescription` — Accepts a multipart `file` upload (`.jpg`, `.jpeg`, `.png`, `.pdf`), extracts OCR tokens, applies parser & safety checks, deletes the temp file immediately in `finally`, and returns `confirmed_medicines` / `verified_medicines`, `uncertain_items_requiring_verification` / `uncertain_items`, `safety_alerts`, `rag_references`, `explanation`, `processing_time_seconds`, and `phi_file_deleted`.
- `POST /chat` — Answers follow-up questions grounded strictly in the active prescription `session_id` or `prescription_context`.

---

## Running Tests

```bash
# Run full non-PDF test suite (OCR image test, parser, SQLite/vector DB, RAG guardrails, FastAPI)
pytest -k "not pdf" -q

# Build frontend production bundle
npm --prefix frontend run build
```

*(To include `test_extract_synthetic_prescription_pdf`, ensure Poppler is installed with `POPPLER_PATH` set or PyMuPDF can load native binaries on your system.)*
