"""Local FAISS RAG engine for CAREBRIDGE AI.

Builds a local FAISS vector store from verified non-PHI medicine references in
``data/medical_references.json`` and retrieves grounded context with source
citations ONLY for ``confirmed_medicines``. Uncertain items are never queried.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import numpy as np
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

DEFAULT_REFERENCES_PATH = Path(__file__).resolve().parent.parent / "data" / "medical_references.json"
DEFAULT_FAISS_DIR = Path(__file__).resolve().parent.parent / "data" / "faiss_index"
NON_DIAGNOSTIC_DISCLAIMER = (
    "Informational only: CAREBRIDGE AI explains medicines on your prescription and "
    "does not diagnose diseases or prescribe treatments. Always confirm questions "
    "with your doctor or pharmacist."
)


class LocalHashingEmbeddings(Embeddings):
    """Deterministic offline L2-normalized n-gram hashing embeddings for local FAISS."""

    def __init__(self, dimensions: int = 512) -> None:
        self.dimensions = dimensions

    def _embed_text(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        normalized = re.sub(r"[^a-z0-9\s]", " ", text.lower())
        tokens = normalized.split()

        features: list[tuple[str, float]] = []
        for token in tokens:
            features.append((f"w:{token}", 2.0))
            padded = f"^{token}$"
            for n in (3, 4):
                for i in range(max(0, len(padded) - n + 1)):
                    features.append((f"c{n}:{padded[i : i + n]}", 1.0))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vector[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0.0:
            vector = [v / norm for v in vector]
        return vector

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of reference documents."""
        return [self._embed_text(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed a single retrieval query."""
        return self._embed_text(text)


def get_embeddings(provider: str = "local") -> Embeddings:
    """Return the configured LangChain Embeddings instance.

    Defaults to ``local`` deterministic embeddings so FAISS runs offline without
    requiring external API keys. Supports ``gemini`` or ``openai`` when keys exist.
    """
    selected = provider.lower().strip()
    if selected == "gemini":
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "your_gemini_api_key_here":
            raise ValueError("GEMINI_API_KEY is required when embedding provider is 'gemini'.")
        model = os.getenv("GEMINI_EMBEDDING_MODEL", "models/text-embedding-004")
        return GoogleGenerativeAIEmbeddings(model=model, google_api_key=api_key)

    if selected == "openai":
        from langchain_openai import OpenAIEmbeddings

        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key or api_key == "your_openai_api_key_here":
            raise ValueError("OPENAI_API_KEY is required when embedding provider is 'openai'.")
        model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        return OpenAIEmbeddings(model=model, api_key=api_key)

    return LocalHashingEmbeddings()


def load_medical_references(references_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load verified medicine reference entries from JSON."""
    path = Path(references_path) if references_path else DEFAULT_REFERENCES_PATH
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    refs = payload.get("references", payload) if isinstance(payload, dict) else payload
    if not isinstance(refs, list):
        raise ValueError(f"Invalid medical references format in {path}")
    return refs


def _reference_to_document(entry: dict[str, Any]) -> Document:
    """Convert a medical reference dictionary into a LangChain Document with citations."""
    canonical = entry.get("canonical_name") or entry["generic_name"]
    generic = entry["generic_name"]
    brands = entry.get("brand_names", [])
    brand_str = ", ".join(brands) if brands else "None listed"

    page_content = (
        f"Medicine: {canonical} | Generic Name: {generic}\n"
        f"Brand Names: {brand_str}\n"
        f"Documented Uses: {entry['documented_uses']}\n"
        f"Standard Instructions: {entry['standard_instructions']}\n"
        f"Key Warnings: {entry['key_warnings']}\n"
        f"Source: {entry['source_name']}"
    )
    metadata = {
        "canonical_name": canonical,
        "generic_name": generic,
        "brand_names": brands,
        "documented_uses": entry["documented_uses"],
        "standard_instructions": entry["standard_instructions"],
        "key_warnings": entry["key_warnings"],
        "source_name": entry["source_name"],
    }
    return Document(page_content=page_content, metadata=metadata)


class LocalNumpyVectorStore:
    """In-memory L2 vector store fallback when FAISS native DLLs are blocked by OS policy."""

    def __init__(self, documents: list[Document], embeddings: Embeddings) -> None:
        self.documents = documents
        self.embeddings = embeddings
        texts = [doc.page_content for doc in documents]
        self.vectors = np.asarray(embeddings.embed_documents(texts), dtype=np.float32)

    def similarity_search_with_score(self, query: str, k: int = 4) -> list[tuple[Document, float]]:
        if len(self.documents) == 0:
            return []
        q_vec = np.asarray(self.embeddings.embed_query(query), dtype=np.float32)
        dists = np.sum((self.vectors - q_vec) ** 2, axis=1)
        top_indices = np.argsort(dists)[:k]
        return [(self.documents[int(idx)], float(dists[int(idx)])) for idx in top_indices]


def build_faiss_index(
    *,
    references_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    embedding_provider: str = "local",
    save: bool = True,
) -> FAISS | LocalNumpyVectorStore:
    """Build a local FAISS vector store (or NumPy L2 fallback if FAISS DLL is blocked)."""
    references = load_medical_references(references_path)
    documents = [_reference_to_document(entry) for entry in references]
    embeddings = get_embeddings(embedding_provider)

    try:
        vectorstore = FAISS.from_documents(documents, embeddings)
        if save:
            target_dir = Path(index_dir) if index_dir else DEFAULT_FAISS_DIR
            target_dir.mkdir(parents=True, exist_ok=True)
            vectorstore.save_local(str(target_dir))
        return vectorstore
    except (ImportError, OSError):
        return LocalNumpyVectorStore(documents, embeddings)


def load_or_build_faiss_index(
    *,
    references_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    embedding_provider: str = "local",
    rebuild: bool = False,
) -> FAISS | LocalNumpyVectorStore:
    """Load an existing local FAISS index or build it (falling back to NumPy if blocked)."""
    target_dir = Path(index_dir) if index_dir else DEFAULT_FAISS_DIR
    faiss_file = target_dir / "index.faiss"
    pkl_file = target_dir / "index.pkl"

    if not rebuild and faiss_file.exists() and pkl_file.exists():
        embeddings = get_embeddings(embedding_provider)
        try:
            return FAISS.load_local(
                str(target_dir),
                embeddings,
                allow_dangerous_deserialization=True,
            )
        except (ImportError, OSError):
            pass

    return build_faiss_index(
        references_path=references_path,
        index_dir=target_dir,
        embedding_provider=embedding_provider,
        save=True,
    )


def _extract_confirmed_list(
    parsed_or_confirmed: dict[str, Any] | list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Strictly extract ONLY ``confirmed_medicines``, ignoring uncertain items."""
    if isinstance(parsed_or_confirmed, dict):
        confirmed = parsed_or_confirmed.get("confirmed_medicines", [])
        uncertain = parsed_or_confirmed.get("uncertain_items_requiring_verification", [])
        return list(confirmed), len(uncertain)
    if isinstance(parsed_or_confirmed, list):
        return list(parsed_or_confirmed), 0
    raise TypeError("Expected parser output dict or list of confirmed medicines.")


def retrieve_for_confirmed_medicines(
    parsed_or_confirmed: dict[str, Any] | list[dict[str, Any]],
    *,
    vectorstore: FAISS | None = None,
    references_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    top_k: int = 2,
    confidence_threshold: float = 0.70,
) -> dict[str, Any]:
    """Retrieve grounded reference context with source citations for confirmed medicines ONLY.

    Uncertain items (or any item with confidence < ``confidence_threshold``) are
    strictly excluded from RAG queries to obey Core Rule 2 (never guess unclear text).
    """
    confirmed_items, skipped_uncertain_count = _extract_confirmed_list(parsed_or_confirmed)
    store = vectorstore or load_or_build_faiss_index(
        references_path=references_path,
        index_dir=index_dir,
    )

    retrieved_explanations: list[dict[str, Any]] = []
    skipped_low_confidence: list[str] = []

    for item in confirmed_items:
        med_name = str(item.get("medicine_name") or "").strip()
        confidence = item.get("confidence")
        if not med_name:
            continue
        if confidence is not None and float(confidence) < confidence_threshold:
            skipped_low_confidence.append(med_name)
            continue

        query = f"Medicine: {med_name} Generic Name: {med_name}"
        hits = store.similarity_search_with_score(query, k=max(top_k, 3))

        # Prefer exact canonical/generic/brand metadata match among top FAISS hits
        # so LASA neighbors never overshadow the confirmed medicine.
        med_lower = med_name.lower()
        chosen_doc: Document | None = None
        chosen_score: float | None = None
        for doc, dist in hits:
            meta = doc.metadata
            aliases = [
                str(meta.get("canonical_name", "")).lower(),
                str(meta.get("generic_name", "")).lower(),
                *[str(b).lower() for b in meta.get("brand_names", [])],
            ]
            if med_lower in aliases:
                chosen_doc = doc
                chosen_score = float(dist)
                break

        if chosen_doc is None and hits:
            chosen_doc, raw_dist = hits[0]
            chosen_score = float(raw_dist)

        if chosen_doc is None:
            continue

        meta = chosen_doc.metadata
        retrieved_explanations.append(
            {
                "medicine_name": med_name,
                "prescribed_dosage": item.get("dosage"),
                "prescribed_schedule": item.get("frequency_plain_english") or item.get("frequency"),
                "prescribed_duration": item.get("duration"),
                "generic_name": meta.get("generic_name"),
                "brand_names": meta.get("brand_names", []),
                "documented_uses": meta.get("documented_uses"),
                "standard_instructions": meta.get("standard_instructions"),
                "key_warnings": meta.get("key_warnings"),
                "source_name": meta.get("source_name"),
                "grounded_context": chosen_doc.page_content,
                "retrieval_distance": round(chosen_score, 4) if chosen_score is not None else None,
            }
        )

    return {
        "retrieved_references": retrieved_explanations,
        "queried_count": len(retrieved_explanations),
        "skipped_uncertain_count": skipped_uncertain_count + len(skipped_low_confidence),
        "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
    }
