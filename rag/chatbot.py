"""Grounded LLM explainer and follow-up chatbot for CAREBRIDGE AI.

Combines confirmed medicines, FAISS RAG references, uncertain items requiring
verification, and deterministic safety alerts into a plain-language response.
Enforces strict guardrails: never diagnose, never prescribe, never guess
uncertain items, and explain strictly from retrieved reference context.
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

from rag.rag_engine import NON_DIAGNOSTIC_DISCLAIMER

STRICT_SYSTEM_PROMPT = """You are CAREBRIDGE AI, a Smart Prescription Explainer and Medicine Safety Assistant.

NON-NEGOTIABLE RULES:
1. NEVER diagnose diseases, speculate about what condition a patient has, or recommend/prescribe medicines or dosage changes. If asked to diagnose, prescribe, or change a dose, politely refuse and advise consulting a licensed doctor or pharmacist.
2. Explain ONLY using the provided grounded reference context and verified prescription items. Do NOT invent uses, doses, or medical claims outside the provided context.
3. NEVER guess unclear handwriting, low-confidence OCR text (< 0.70), or Look-Alike Sound-Alike (LASA) conflicts.
4. ALWAYS highlight `uncertain_items_requiring_verification` prominently AT THE TOP of your explanation so the user confirms them with their doctor or pharmacist first.
5. ALWAYS highlight `safety_alerts` (Major, Moderate, Minor interactions and duplicate active ingredients) clearly before general medicine details.
6. Use calm, clear, plain English suitable for a patient, and include source citations provided in the context.
"""

DIAGNOSTIC_OR_PRESCRIBING_PATTERN = re.compile(
    r"\b("
    r"diagnos[ei]s?|what\s+(?:disease|illness|condition)\s+do\s+i\s+have|"
    r"do\s+i\s+have\s+(?:cancer|diabetes|infection|asthma|hypertension|covid|flu|pneumonia)|"
    r"prescribe|what\s+medicine\s+should\s+i\s+take|what\s+should\s+i\s+take\s+for|"
    r"recommend\s+(?:a\s+)?(?:drug|medicine|medication|antibiotic|dose)|"
    r"can\s+i\s+(?:stop|skip|double|increase|decrease|change)\s+(?:my\s+)?(?:dose|medicine|medication|tablet|pill)|"
    r"\bshould\s+i\s+(?:stop|start|switch)\b|"
    r"(?:^|[.?!]\s+)(?:should|can)\s+i\s+take\b"
    r")\b",
    re.IGNORECASE,
)


def is_diagnostic_or_prescribing_query(question: str) -> bool:
    """Detect user prompts asking for a diagnosis, prescription, or dose change."""
    return bool(DIAGNOSTIC_OR_PRESCRIBING_PATTERN.search(question or ""))


def _call_ollama_generate(
    *,
    prompt: str,
    system_prompt: str,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
    num_predict: int = 150,
) -> str | None:
    """Call local Ollama `/api/generate` endpoint and return generated text or None."""
    target_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
    target_model = (model or os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")).strip()
    req_timeout = timeout if timeout is not None else float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "10.0"))
    try:
        with httpx.Client(timeout=req_timeout) as client:
            resp = client.post(
                f"{target_url}/api/generate",
                json={
                    "model": target_model,
                    "system": system_prompt,
                    "prompt": prompt,
                    "stream": False,
                    "keep_alive": "24h",
                    "options": {
                        "temperature": 0.1,
                        "num_ctx": 2048,
                        "num_predict": num_predict,
                    },
                },
            )
            resp.raise_for_status()
            text = str(resp.json().get("response", "") or "").strip()
            return text or None
    except Exception:
        return None


def _get_chat_llm():
    """Return a configured LangChain chat model (Gemini or OpenAI), or None if using Ollama/unconfigured."""
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if api_key and api_key != "your_openai_api_key_here":
            from langchain_openai import ChatOpenAI

            model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            return ChatOpenAI(model=model_name, api_key=api_key, temperature=0.1)
        return None

    if provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if api_key and api_key != "your_gemini_api_key_here":
            from langchain_google_genai import ChatGoogleGenerativeAI

            model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            return ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key, temperature=0.1)
        return None

    return None


def _build_deterministic_explanation(
    *,
    confirmed_medicines: list[dict[str, Any]],
    rag_references: list[dict[str, Any]],
    uncertain_items: list[dict[str, Any]],
    safety_alerts: dict[str, Any],
) -> str:
    """Build a structured, strictly grounded plain-language explanation without LLM calls."""
    sections: list[str] = []

    # 1. Top priority: Uncertain items requiring doctor/pharmacist confirmation
    if uncertain_items:
        lines = [
            "### ⚠️ Items Requiring Doctor or Pharmacist Confirmation (Read First)",
            "The following prescription lines could not be confirmed safely and were **not** guessed:",
        ]
        for item in uncertain_items:
            raw = item.get("raw_text", "Unknown line")
            reasons = "; ".join(item.get("reasons", [])) or "Requires manual verification"
            matches = item.get("possible_matches") or []
            match_note = (
                f" — Close candidates to verify: {', '.join(m['name'] for m in matches)}"
                if matches
                else ""
            )
            lines.append(f"- **`{raw}`**: {reasons}{match_note}. *Please confirm directly with your prescribing doctor or pharmacist.*")
        sections.append("\n".join(lines))

    # 2. Safety alerts (Major interactions & duplicate ingredients first)
    interactions = safety_alerts.get("interactions", [])
    duplicates = safety_alerts.get("duplicate_ingredients", [])
    if interactions or duplicates:
        lines = ["### 🛡️ Medicine Safety Alerts"]
        for dup in duplicates:
            lines.append(f"- **[{dup.get('severity', 'Major')} — Duplicate Ingredient]** {dup['warning']}")
        for alert in interactions:
            lines.append(
                f"- **[{alert['severity']} Interaction: {alert['medicine_1']} + {alert['medicine_2']}]** "
                f"{alert['explanation']} *(Source: {alert.get('source_name', 'Local DDI Reference')})*"
            )
        sections.append("\n".join(lines))

    # 3. Grounded explanations for confirmed medicines ONLY
    ref_by_name = {
        str(ref.get("medicine_name", "")).lower(): ref for ref in rag_references
    }
    if confirmed_medicines:
        lines = ["### 💊 Confirmed Medicines (Plain-Language Guide)"]
        for med in confirmed_medicines:
            name = med.get("medicine_name", "Unknown")
            dosage = med.get("dosage") or "Not specified"
            schedule = med.get("frequency_plain_english") or med.get("frequency") or "As directed"
            duration = med.get("duration")
            schedule_text = f"{schedule} for {duration}" if duration else schedule

            ref = ref_by_name.get(name.lower())
            lines.append(f"**{name} ({dosage})** — Schedule: *{schedule_text}*")
            if med.get("lasa_warning"):
                lines.append(f"  - *Verification Note:* {med['lasa_warning']}")
            if ref:
                lines.append(f"  - **Documented Use:** {ref['documented_uses']}")
                lines.append(f"  - **Standard Instructions:** {ref['standard_instructions']}")
                lines.append(f"  - **Key Warnings:** {ref['key_warnings']}")
                lines.append(f"  - **Source:** {ref['source_name']}")
            else:
                lines.append("  - No matching local reference entry was found; please ask your pharmacist for full counseling details.")
        sections.append("\n".join(lines))
    elif not uncertain_items:
        sections.append("No medicines were detected on the uploaded prescription. Please try a clearer image or consult your pharmacist.")

    sections.append(f"---\n*{NON_DIAGNOSTIC_DISCLAIMER}*")
    return "\n\n".join(sections)


def _format_grounding_bundle(
    *,
    confirmed_medicines: list[dict[str, Any]],
    rag_references: list[dict[str, Any]],
    uncertain_items: list[dict[str, Any]],
    safety_alerts: dict[str, Any],
) -> str:
    """Serialize all grounded data into a prompt block for the LLM."""
    parts: list[str] = ["=== UNCERTAIN ITEMS REQUIRING CONFIRMATION (MUST APPEAR FIRST) ==="]
    if uncertain_items:
        for item in uncertain_items:
            parts.append(
                f"- Raw: {item.get('raw_text')} | Confidence: {item.get('confidence')} | "
                f"Reasons: {', '.join(item.get('reasons', []))} | "
                f"Possible LASA candidates: {[m['name'] for m in item.get('possible_matches', [])]}"
            )
    else:
        parts.append("- None")

    parts.append("\n=== SAFETY ALERTS ===")
    for dup in safety_alerts.get("duplicate_ingredients", []):
        parts.append(f"- [Major Duplicate] {dup.get('warning')}")
    for alert in safety_alerts.get("interactions", []):
        parts.append(
            f"- [{alert.get('severity')}] {alert.get('medicine_1')} + {alert.get('medicine_2')}: "
            f"{alert.get('explanation')} (Source: {alert.get('source_name')})"
        )
    if not safety_alerts.get("duplicate_ingredients") and not safety_alerts.get("interactions"):
        parts.append("- No interactions or duplicate active ingredients detected among confirmed medicines.")

    parts.append("\n=== CONFIRMED MEDICINES & RETRIEVED RAG CONTEXT ===")
    ref_by_name = {str(r.get("medicine_name", "")).lower(): r for r in rag_references}
    for med in confirmed_medicines:
        name = med.get("medicine_name", "")
        ref = ref_by_name.get(name.lower(), {})
        parts.append(
            f"- Medicine: {name} | Dosage: {med.get('dosage')} | "
            f"Schedule: {med.get('frequency_plain_english') or med.get('frequency')} | "
            f"Duration: {med.get('duration')}\n"
            f"  Retrieved Context: {ref.get('grounded_context', 'No reference available.')}"
        )

    return "\n".join(parts)


def generate_prescription_explanation(
    *,
    confirmed_medicines: list[dict[str, Any]],
    rag_references: list[dict[str, Any]],
    uncertain_items: list[dict[str, Any]],
    safety_alerts: dict[str, Any],
    use_llm: bool = True,
) -> dict[str, Any]:
    """Generate a clear, grounded plain-language prescription explanation."""
    deterministic = _build_deterministic_explanation(
        confirmed_medicines=confirmed_medicines,
        rag_references=rag_references,
        uncertain_items=uncertain_items,
        safety_alerts=safety_alerts,
    )

    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    if use_llm and provider == "ollama":
        if not confirmed_medicines:
            return {
                "explanation": deterministic,
                "generation_mode": "grounded_deterministic",
                "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
            }
        ref_by_name = {str(r.get("medicine_name", "")).lower(): r for r in rag_references}
        med_facts = [
            f"{m.get('medicine_name')} ({m.get('dosage') or 'dose N/A'}, "
            f"{m.get('frequency_plain_english') or m.get('frequency') or 'as directed'}): "
            f"{ref_by_name.get(str(m.get('medicine_name', '')).lower(), {}).get('documented_uses', 'Verified prescription medicine.')}"
            for m in confirmed_medicines
        ]
        compact_context = "\n".join(med_facts) if med_facts else "No confirmed medicines yet."
        user_prompt = (
            "Write a calm, accurate 2-sentence patient summary using ONLY these verified medicines. "
            "Do NOT invent schedules, do NOT mention unverified items, and do NOT diagnose:\n"
            f"{compact_context}"
        )
        ollama_text = _call_ollama_generate(
            prompt=user_prompt,
            system_prompt="You are CAREBRIDGE AI. Summarize ONLY the provided verified medicines in 2 plain-English sentences. Never diagnose or prescribe.",
            timeout=10.0,
            num_predict=150,
        )
        if ollama_text:
            lead_alerts: list[str] = []
            if uncertain_items:
                lead_alerts.append(
                    f"⚠️ {len(uncertain_items)} item(s) require doctor or pharmacist confirmation first "
                    f"({', '.join(str(u.get('raw_text', '')) for u in uncertain_items[:3])})."
                )
            interactions = safety_alerts.get("interactions", [])
            duplicates = safety_alerts.get("duplicate_ingredients", [])
            if interactions or duplicates:
                lead_alerts.append(
                    f"🛡️ {len(interactions) + len(duplicates)} medication safety alert(s) detected—review Safety Alerts above."
                )
            final_summary = "\n\n".join([*lead_alerts, ollama_text, f"*{NON_DIAGNOSTIC_DISCLAIMER}*"])
            return {
                "explanation": final_summary,
                "generation_mode": "ollama_local_grounded",
                "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
            }
        return {
            "explanation": deterministic,
            "generation_mode": "grounded_deterministic_fallback",
            "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
        }

    llm = _get_chat_llm() if use_llm else None
    if llm is None:
        return {
            "explanation": deterministic,
            "generation_mode": "grounded_deterministic",
            "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
        }

    from langchain_core.messages import HumanMessage, SystemMessage

    grounding_bundle = _format_grounding_bundle(
        confirmed_medicines=confirmed_medicines,
        rag_references=rag_references,
        uncertain_items=uncertain_items,
        safety_alerts=safety_alerts,
    )
    user_prompt = (
        "Summarize this prescription analysis for the patient using ONLY the grounded data below.\n"
        "Structure your response in this exact order:\n"
        "1. Uncertain Items Requiring Doctor/Pharmacist Confirmation (at the very top if any exist)\n"
        "2. Safety Alerts (if any exist)\n"
        "3. Plain-Language Medicine Explanations with Source Citations (confirmed medicines only)\n"
        "4. Non-diagnostic medical disclaimer.\n\n"
        f"{grounding_bundle}"
    )

    try:
        response = llm.invoke(
            [
                SystemMessage(content=STRICT_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        content = str(getattr(response, "content", "") or "").strip()
        if content:
            return {
                "explanation": content,
                "generation_mode": "llm_grounded",
                "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
            }
    except Exception:
        # Fail safe to deterministic grounded output rather than crashing or guessing
        pass

    return {
        "explanation": deterministic,
        "generation_mode": "grounded_deterministic_fallback",
        "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
    }


def answer_followup_question(
    question: str,
    *,
    session_context: dict[str, Any],
    chat_history: list[dict[str, str]] | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Answer a patient follow-up question strictly grounded in the prescription session."""
    clean_question = (question or "").strip()
    if not clean_question:
        return {
            "answer": "Please enter a question about one of the confirmed medicines or safety alerts on your prescription.",
            "refused": False,
            "generation_mode": "validation",
            "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
        }

    # Core Rule 1: Refuse any diagnostic, prescribing, or dose-change requests immediately
    if is_diagnostic_or_prescribing_query(clean_question):
        return {
            "answer": (
                "I cannot diagnose medical conditions, prescribe medicines, or advise changing or stopping "
                "a prescribed dose. Please consult your prescribing doctor or a licensed pharmacist for "
                "medical advice tailored to your health."
            ),
            "refused": True,
            "generation_mode": "guardrail_refusal",
            "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
        }

    confirmed_medicines = session_context.get("confirmed_medicines", [])
    rag_references = session_context.get("rag_references", [])
    uncertain_items = session_context.get("uncertain_items_requiring_verification", [])
    safety_alerts = session_context.get("safety_alerts", {})

    # Core Rule 2: Never guess if user asks specifically about an unconfirmed/uncertain item
    q_lower = clean_question.lower()
    for item in uncertain_items:
        cand = str(item.get("candidate_medicine") or "").strip().lower()
        if cand and len(cand) >= 4 and cand in q_lower:
            return {
                "answer": (
                    f"The item `{item.get('raw_text')}` is currently flagged for doctor or pharmacist "
                    f"verification ({'; '.join(item.get('reasons', []))}). To stay safe, CAREBRIDGE AI "
                    "does not guess or explain unconfirmed medicines—please confirm it with your doctor or pharmacist first."
                ),
                "refused": True,
                "generation_mode": "uncertainty_guardrail",
                "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
            }

    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    if use_llm and provider == "ollama":
        grounding_bundle = _format_grounding_bundle(
            confirmed_medicines=confirmed_medicines,
            rag_references=rag_references,
            uncertain_items=uncertain_items,
            safety_alerts=safety_alerts,
        )
        history_lines: list[str] = []
        for turn in (chat_history or [])[-6:]:
            role = turn.get("role", "").upper()
            text = str(turn.get("content", "")).strip()
            if text:
                history_lines.append(f"{role}: {text}")
        history_block = "\n".join(history_lines) if history_lines else "None"

        system_prompt = (
            f"{STRICT_SYSTEM_PROMPT}\n\n"
            "Answer the user's follow-up question ONLY from the session prescription context below. "
            "If the answer is not in the provided context, say you do not have that information and "
            "recommend asking their doctor or pharmacist.\n\n"
            f"{grounding_bundle}"
        )
        prompt = (
            f"Recent Conversation:\n{history_block}\n\n"
            f"Patient Question: {clean_question}\n\n"
            "Grounded Answer:"
        )
        ollama_answer = _call_ollama_generate(
            prompt=prompt,
            system_prompt=system_prompt,
            timeout=25.0,
            num_predict=250,
        )
        if ollama_answer:
            return {
                "answer": ollama_answer,
                "refused": False,
                "generation_mode": "ollama_local_grounded",
                "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
            }

    llm = _get_chat_llm() if use_llm else None
    if llm is not None:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        grounding_bundle = _format_grounding_bundle(
            confirmed_medicines=confirmed_medicines,
            rag_references=rag_references,
            uncertain_items=uncertain_items,
            safety_alerts=safety_alerts,
        )
        messages: list[Any] = [
            SystemMessage(
                content=(
                    f"{STRICT_SYSTEM_PROMPT}\n\n"
                    "Answer the user's follow-up question ONLY from the session prescription context below. "
                    "If the answer is not in the provided context, say you do not have that information and "
                    "recommend asking their doctor or pharmacist.\n\n"
                    f"{grounding_bundle}"
                )
            )
        ]
        for turn in (chat_history or [])[-6:]:
            role = turn.get("role", "").lower()
            text = str(turn.get("content", "")).strip()
            if not text:
                continue
            if role == "assistant":
                messages.append(AIMessage(content=text))
            else:
                messages.append(HumanMessage(content=text))
        messages.append(HumanMessage(content=clean_question))

        try:
            response = llm.invoke(messages)
            content = str(getattr(response, "content", "") or "").strip()
            if content:
                return {
                    "answer": content,
                    "refused": False,
                    "generation_mode": "llm_grounded",
                    "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
                }
        except Exception:
            pass

    # Deterministic grounded fallback Q&A from retrieved references and safety alerts
    matched_sections: list[str] = []
    for ref in rag_references:
        med = str(ref.get("medicine_name", ""))
        generic = str(ref.get("generic_name", ""))
        uses = str(ref.get("documented_uses", ""))
        if med.lower() in q_lower or generic.lower() in q_lower:
            matched_sections.append(
                f"**{med}** ({ref.get('prescribed_dosage') or 'dose not listed'}, "
                f"{ref.get('prescribed_schedule') or 'as directed'}):\n"
                f"- **Documented Use:** {uses}\n"
                f"- **Standard Instructions:** {ref.get('standard_instructions')}\n"
                f"- **Key Warnings:** {ref.get('key_warnings')}\n"
                f"- **Source:** {ref.get('source_name')}"
            )

    # Match purpose/symptom keywords (e.g. "fever", "pain", "acid", "cholesterol") against grounded documented_uses
    if not matched_sections:
        query_keywords = [
            w for w in re.findall(r"[a-z]{4,}", q_lower)
            if w not in {"which", "what", "medicine", "medicines", "drug", "drugs", "take", "used", "about", "this", "that", "have", "with", "explain", "simply"}
        ]
        for ref in rag_references:
            uses_lower = str(ref.get("documented_uses", "")).lower()
            if any(kw in uses_lower for kw in query_keywords):
                med = str(ref.get("medicine_name", ""))
                matched_sections.append(
                    f"**{med}** ({ref.get('prescribed_dosage') or 'dose not listed'}, "
                    f"{ref.get('prescribed_schedule') or 'as directed'}) has the documented use: "
                    f"{ref.get('documented_uses')} *(Source: {ref.get('source_name')})*"
                )

    if any(word in q_lower for word in ("pharmacist", "doctor", "ask", "uncertain", "verify", "unclear", "confirm")):
        if uncertain_items:
            lines = ["**Items to confirm with your doctor or pharmacist:**"]
            for item in uncertain_items:
                reasons = "; ".join(item.get("reasons", [])) or "Needs verification"
                matches = [m.get("name") for m in item.get("possible_matches", []) if m.get("name")]
                cand_note = f" (Could this be {' or '.join(matches)}?)" if matches else ""
                lines.append(f"- `{item.get('raw_text')}` — {reasons}{cand_note}")
            matched_sections.append("\n".join(lines))
        elif safety_alerts.get("interactions") or safety_alerts.get("duplicate_ingredients"):
            matched_sections.append("No uncertain OCR items were flagged, though you should review the safety alerts below with your pharmacist.")

    if any(word in q_lower for word in ("schedule", "timing", "routine", "simply", "when", "morning", "night")):
        if confirmed_medicines:
            sched_lines = ["**Your confirmed medicine schedule (plain English):**"]
            for med in confirmed_medicines:
                name = med.get("medicine_name", "Unknown")
                dosage = med.get("dosage") or "dose not specified"
                sched = med.get("frequency_plain_english") or med.get("frequency") or "As directed"
                dur = f" for {med['duration']}" if med.get("duration") else ""
                sched_lines.append(f"- **{name} ({dosage})**: {sched}{dur}")
            matched_sections.append("\n".join(sched_lines))

    if any(word in q_lower for word in ("interact", "safety", "warning", "alert", "safe", "together")):
        for alert in safety_alerts.get("interactions", []):
            matched_sections.append(
                f"- **[{alert['severity']} Interaction: {alert['medicine_1']} + {alert['medicine_2']}]** "
                f"{alert['explanation']} (Source: {alert.get('source_name')})"
            )
        for dup in safety_alerts.get("duplicate_ingredients", []):
            matched_sections.append(f"- **[Major Duplicate]** {dup['warning']}")

    if matched_sections:
        answer_text = "\n\n".join(matched_sections) + f"\n\n*{NON_DIAGNOSTIC_DISCLAIMER}*"
    else:
        confirmed_list = ", ".join(m.get("medicine_name", "") for m in confirmed_medicines) or "none"
        answer_text = (
            f"Based on your current verified prescription items ({confirmed_list}), I can only answer "
            "questions using the retrieved reference information for those confirmed medicines and their "
            "safety alerts. For anything outside that scope, please check with your doctor or pharmacist."
        )

    return {
        "answer": answer_text,
        "refused": False,
        "generation_mode": "grounded_deterministic",
        "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
    }
