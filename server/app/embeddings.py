"""Embeddings factory: local (sentence-transformers) or OpenAI."""
from langchain_community.embeddings import HuggingFaceEmbeddings, OpenAIEmbeddings
from .config import settings

def get_embeddings():
    backend = settings.EMBEDDING_BACKEND.lower()
    if backend == "local":
        return HuggingFaceEmbeddings(model_name=settings.EMBEDDING_MODEL, encode_kwargs={"normalize_embeddings": True})
    elif backend == "openai":
        return OpenAIEmbeddings(model=settings.EMBEDDING_MODEL)
    else:
        raise ValueError(f"Unknown EMBEDDING_BACKEND: {backend}")
