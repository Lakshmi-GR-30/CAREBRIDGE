"""Local FAISS vector store using Ollama `nomic-embed-text` (with offline hashing fallback).

Builds and queries ``database/faiss_index/`` over verified plain-language drug
monographs stored in ``database/carebridge.db``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from database.db_manager import ensure_db_ready, get_all_monographs
from rag.rag_engine import LocalHashingEmbeddings, LocalNumpyVectorStore, NON_DIAGNOSTIC_DISCLAIMER

DEFAULT_VECTOR_DIR = Path(__file__).resolve().parent / "faiss_index"
DEFAULT_OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
_VECTOR_STORE_CACHE: dict[tuple[str, str], FAISS | LocalNumpyVectorStore] = {}


class OllamaNomicEmbeddings(Embeddings):
    """LangChain Embeddings wrapper calling local Ollama `/api/embed` (`nomic-embed-text`)."""

    def __init__(
        self,
        model: str = DEFAULT_EMBED_MODEL,
        base_url: str = DEFAULT_OLLAMA_BASE_URL,
        timeout: float = 120.0,
        batch_size: int = 32,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.batch_size = batch_size

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        all_vectors: list[list[float]] = []
        with httpx.Client(timeout=self.timeout) as client:
            for start in range(0, len(texts), self.batch_size):
                chunk = texts[start : start + self.batch_size]
                resp = client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.model, "input": chunk, "keep_alive": "24h"},
                )
                if resp.status_code == 404:
                    # Fallback for older Ollama servers supporting /api/embeddings only
                    for text in chunk:
                        single = client.post(
                            f"{self.base_url}/api/embeddings",
                            json={"model": self.model, "prompt": text, "keep_alive": "24h"},
                        )
                        single.raise_for_status()
                        all_vectors.append(single.json()["embedding"])
                else:
                    resp.raise_for_status()
                    all_vectors.extend(resp.json()["embeddings"])
        return all_vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed_batch(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._embed_batch([text])[0]


def is_ollama_model_available(
    model_name: str = DEFAULT_EMBED_MODEL,
    base_url: str = DEFAULT_OLLAMA_BASE_URL,
) -> bool:
    """Check whether Ollama is reachable and has the requested model pulled."""
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{base_url.rstrip('/')}/api/tags")
            resp.raise_for_status()
            models = resp.json().get("models", [])
            names = {str(m.get("name", "")).split(":")[0] for m in models}
            full_names = {str(m.get("name", "")) for m in models}
            target_short = model_name.split(":")[0]
            return model_name in full_names or target_short in names
    except Exception:
        return False


def get_local_embeddings(prefer_ollama: bool = True) -> tuple[Embeddings, str]:
    """Return Ollama `nomic-embed-text` embeddings when available, else local hashing fallback."""
    if prefer_ollama and is_ollama_model_available(DEFAULT_EMBED_MODEL, DEFAULT_OLLAMA_BASE_URL):
        return OllamaNomicEmbeddings(), f"ollama:{DEFAULT_EMBED_MODEL}"
    return LocalHashingEmbeddings(), "local_hashing"


def _monograph_to_document(entry: dict[str, Any]) -> Document:
    canonical = entry["canonical_name"]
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


def _save_numpy_fallback(
    target_dir: Path,
    store: LocalNumpyVectorStore,
    provider_tag: str,
) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    np.save(str(target_dir / "vectors.npy"), store.vectors)
    docs_payload = [
        {"page_content": d.page_content, "metadata": d.metadata}
        for d in store.documents
    ]
    (target_dir / "documents.json").write_text(
        json.dumps(docs_payload, indent=2),
        encoding="utf-8",
    )
    (target_dir / "embedding_meta.json").write_text(
        json.dumps(
            {
                "provider": provider_tag,
                "backend": "numpy_l2_fallback",
                "monograph_count": len(store.documents),
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def _load_numpy_fallback(
    target_dir: Path,
    embeddings: Embeddings,
) -> LocalNumpyVectorStore | None:
    vec_file = target_dir / "vectors.npy"
    docs_file = target_dir / "documents.json"
    if not (vec_file.exists() and docs_file.exists()):
        return None
    docs_raw = json.loads(docs_file.read_text(encoding="utf-8"))
    documents = [
        Document(page_content=d["page_content"], metadata=d["metadata"])
        for d in docs_raw
    ]
    store = LocalNumpyVectorStore.__new__(LocalNumpyVectorStore)
    store.documents = documents
    store.embeddings = embeddings
    store.vectors = np.load(str(vec_file))
    return store


def build_vector_store(
    *,
    db_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    prefer_ollama: bool = True,
    save: bool = True,
) -> FAISS | LocalNumpyVectorStore:
    """Build local FAISS index over SQLite drug monographs and save to ``database/faiss_index/``."""
    db_file = ensure_db_ready(db_path)
    monographs = get_all_monographs(db_file)
    documents = [_monograph_to_document(m) for m in monographs]
    embeddings, provider_tag = get_local_embeddings(prefer_ollama=prefer_ollama)
    target_dir = Path(index_dir) if index_dir else DEFAULT_VECTOR_DIR

    try:
        store = FAISS.from_documents(documents, embeddings)
        if save:
            target_dir.mkdir(parents=True, exist_ok=True)
            store.save_local(str(target_dir))
            (target_dir / "embedding_meta.json").write_text(
                json.dumps(
                    {
                        "provider": provider_tag,
                        "backend": "faiss",
                        "monograph_count": len(documents),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        return store
    except (ImportError, OSError):
        fallback_store = LocalNumpyVectorStore(documents, embeddings)
        if save:
            _save_numpy_fallback(target_dir, fallback_store, provider_tag)
        return fallback_store


def load_or_build_vector_store(
    *,
    db_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    prefer_ollama: bool = True,
    rebuild: bool = False,
) -> FAISS | LocalNumpyVectorStore:
    """Load saved FAISS (or NumPy L2) index if compatible with current embeddings, otherwise rebuild."""
    target_dir = Path(index_dir) if index_dir else DEFAULT_VECTOR_DIR
    cache_key = (str(target_dir.resolve()), str(prefer_ollama))
    if not rebuild and db_path is None and cache_key in _VECTOR_STORE_CACHE:
        return _VECTOR_STORE_CACHE[cache_key]

    faiss_file = target_dir / "index.faiss"
    pkl_file = target_dir / "index.pkl"
    meta_file = target_dir / "embedding_meta.json"

    embeddings, provider_tag = get_local_embeddings(prefer_ollama=prefer_ollama)

    if not rebuild and meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
        if meta.get("provider") == provider_tag:
            if faiss_file.exists() and pkl_file.exists():
                try:
                    loaded = FAISS.load_local(
                        str(target_dir),
                        embeddings,
                        allow_dangerous_deserialization=True,
                    )
                    if db_path is None:
                        _VECTOR_STORE_CACHE[cache_key] = loaded
                    return loaded
                except (ImportError, OSError):
                    pass
            loaded_np = _load_numpy_fallback(target_dir, embeddings)
            if loaded_np is not None:
                if db_path is None:
                    _VECTOR_STORE_CACHE[cache_key] = loaded_np
                return loaded_np

    built = build_vector_store(
        db_path=db_path,
        index_dir=target_dir,
        prefer_ollama=prefer_ollama,
        save=True,
    )
    if db_path is None:
        _VECTOR_STORE_CACHE[cache_key] = built
    return built


def cache_monograph_in_vector_store(
    monograph: dict[str, Any],
    *,
    index_dir: str | Path | None = None,
) -> None:
    """Append a newly cached monograph to the in-memory/on-disk vector store without full rebuild."""
    doc = _monograph_to_document(monograph)
    canonical_lower = str(monograph.get("canonical_name", "")).lower()
    target_dir = Path(index_dir) if index_dir else DEFAULT_VECTOR_DIR

    for key, store in list(_VECTOR_STORE_CACHE.items()):
        if hasattr(store, "documents"):
            if not any(str(d.metadata.get("canonical_name", "")).lower() == canonical_lower for d in store.documents):
                store.documents.append(doc)
                if hasattr(store, "vectors") and hasattr(store, "embeddings"):
                    try:
                        new_vec = np.asarray(store.embeddings.embed_documents([doc.page_content]), dtype=np.float32)
                        if store.vectors.size == 0:
                            store.vectors = new_vec
                        elif new_vec.shape[1] == store.vectors.shape[1]:
                            store.vectors = np.vstack([store.vectors, new_vec])
                    except Exception:
                        pass
                meta_file = target_dir / "embedding_meta.json"
                if meta_file.exists() and hasattr(store, "vectors"):
                    try:
                        meta = json.loads(meta_file.read_text(encoding="utf-8"))
                        if store.vectors.shape[0] == len(store.documents):
                            _save_numpy_fallback(target_dir, store, str(meta.get("provider", "local_hashing")))
                    except Exception:
                        pass
        elif hasattr(store, "add_documents"):
            try:
                store.add_documents([doc])
                store.save_local(str(target_dir))
            except Exception:
                pass


def retrieve_monographs_for_medicines(
    parsed_or_confirmed: dict[str, Any] | list[dict[str, Any]],
    *,
    db_path: str | Path | None = None,
    index_dir: str | Path | None = None,
    prefer_ollama: bool = True,
    confidence_threshold: float = 0.70,
    top_k: int = 3,
) -> dict[str, Any]:
    """Retrieve grounded drug monographs from local FAISS strictly for confirmed medicines."""
    if isinstance(parsed_or_confirmed, dict):
        confirmed_items = list(parsed_or_confirmed.get("confirmed_medicines", []))
        skipped_uncertain = len(parsed_or_confirmed.get("uncertain_items_requiring_verification", []))
    else:
        confirmed_items = list(parsed_or_confirmed)
        skipped_uncertain = 0

    store = load_or_build_vector_store(
        db_path=db_path,
        index_dir=index_dir,
        prefer_ollama=prefer_ollama,
    )

    retrieved: list[dict[str, Any]] = []
    skipped_low_conf = 0

    for item in confirmed_items:
        med_name = str(item.get("medicine_name") or "").strip()
        conf = item.get("confidence")
        if not med_name:
            continue
        if conf is not None and float(conf) < confidence_threshold:
            skipped_low_conf += 1
            continue

        med_lower = med_name.lower()
        chosen_doc: Document | None = None
        chosen_score: float | None = None

        # Instant exact canonical/generic/brand lookup against verified SQLite-backed documents (<1ms)
        store_docs = getattr(store, "documents", None)
        if store_docs is None and hasattr(store, "docstore") and hasattr(store.docstore, "_dict"):
            store_docs = list(store.docstore._dict.values())

        if store_docs:
            for doc in store_docs:
                meta = doc.metadata
                aliases = [
                    str(meta.get("canonical_name", "")).lower(),
                    str(meta.get("generic_name", "")).lower(),
                    *[str(b).lower() for b in meta.get("brand_names", [])],
                ]
                if med_lower in aliases:
                    chosen_doc = doc
                    chosen_score = 0.0
                    break

        if chosen_doc is None:
            query = f"Medicine: {med_name} Generic Name: {med_name}"
            hits = store.similarity_search_with_score(query, k=max(top_k, 3))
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
        retrieved.append(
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
        "retrieved_references": retrieved,
        "queried_count": len(retrieved),
        "skipped_uncertain_count": skipped_uncertain + skipped_low_conf,
        "disclaimer": NON_DIAGNOSTIC_DISCLAIMER,
    }


if __name__ == "__main__":
    vs = build_vector_store(prefer_ollama=True, save=True)
    meta_file = DEFAULT_VECTOR_DIR / "embedding_meta.json"
    print("FAISS vector store built at:", DEFAULT_VECTOR_DIR)
    if meta_file.exists():
        print("Metadata:", meta_file.read_text(encoding="utf-8"))
