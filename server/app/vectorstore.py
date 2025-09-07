"""Vector store adapters for pgvector and Chroma, plus doc registry helpers."""
import os, time, json, uuid, pathlib
from typing import List, Dict, Any
from langchain_community.vectorstores import Chroma
from langchain_community.vectorstores.pgvector import PGVector
from langchain_community.docstore.document import Document
from .embeddings import get_embeddings
from .config import settings
import logging

logger = logging.getLogger(__name__)

REGISTRY_PATH = pathlib.Path(settings.VECTOR_DIR) / "doc_registry.json"

def _load_registry():
    if REGISTRY_PATH.exists():
        return json.loads(REGISTRY_PATH.read_text())
    return {"documents": []}

def _save_registry(reg):
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2))

def _pg_conn_str():
    return f"postgresql+psycopg://{settings.PG_USER}:{settings.PG_PASSWORD}@{settings.PG_HOST}:{settings.PG_PORT}/{settings.PG_DB}"

def vector_store():
    backend = settings.VECTOR_BACKEND.lower()
    if backend == "pgvector":
        try:
            return PGVector(
                collection_name=settings.PG_COLLECTION,
                connection_string=_pg_conn_str(),
                embedding_function=get_embeddings(),
                use_jsonb=True,
            )
        except ModuleNotFoundError as e:
            # Helpful fallback: if Python package `pgvector` is not installed in the image,
            # log a clear message and fall back to a local Chroma store so ingestion still works.
            logger.warning("pgvector Python package not found (%s). Falling back to Chroma. To use pgvector install the `pgvector` package in the server container.", e)
            os.makedirs(settings.VECTOR_DIR, exist_ok=True)
            return Chroma(collection_name=settings.PG_COLLECTION, persist_directory=settings.VECTOR_DIR, embedding_function=get_embeddings())
        except Exception as e:
            # Re-raise with context for easier debugging
            raise RuntimeError(f"Failed to initialize PGVector backend: {e}") from e
    elif backend == "chroma":
        os.makedirs(settings.VECTOR_DIR, exist_ok=True)
        return Chroma(collection_name=settings.PG_COLLECTION, persist_directory=settings.VECTOR_DIR, embedding_function=get_embeddings())
    else:
        raise ValueError(f"Unknown VECTOR_BACKEND: {backend}")

def add_documents(docs: List[Document], doc_name: str, source_path: str | None = None) -> Dict[str, Any]:
    vs = vector_store()
    doc_id = str(uuid.uuid4())
    ids = []
    for i, d in enumerate(docs):
        md = d.metadata or {}
        md["doc_id"] = doc_id
        md["source_name"] = doc_name
        if source_path:
            md["source_path"] = source_path
        d.metadata = md
        ids.append(f"{doc_id}:{i}")

    vs.add_documents(docs, ids=ids)
    if isinstance(vs, Chroma):
        vs.persist()

    reg = _load_registry()
    reg["documents"].append({
        "doc_id": doc_id,
        "name": doc_name,
        "source_path": source_path,
        "chunk_ids": ids,
        "chunks": len(docs),
        "added_at": int(time.time())
    })
    _save_registry(reg)
    return {"doc_id": doc_id, "chunks": len(docs)}

def list_documents() -> Dict[str, Any]:
    return _load_registry()

def delete_document(doc_id: str) -> Dict[str, Any]:
    vs = vector_store()
    reg = _load_registry()
    doc = next((d for d in reg["documents"] if d["doc_id"] == doc_id), None)
    if not doc:
        return {"deleted": 0}
    ids = doc.get("chunk_ids", [])
    if ids:
        vs.delete(ids=ids)
    if isinstance(vs, Chroma):
        vs.persist()

    reg["documents"] = [d for d in reg["documents"] if d["doc_id"] != doc_id]
    _save_registry(reg)
    return {"deleted": len(ids)}
