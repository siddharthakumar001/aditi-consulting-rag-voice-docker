"""Document loaders and chunking pipeline for ingestion."""
from typing import List, Dict, Any
from pathlib import Path
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.docstore.document import Document
from .vectorstore import add_documents

SUPPORTED = {".pdf", ".txt", ".md"}

def load_file(path: Path) -> List[Document]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        loader = PyPDFLoader(str(path))
        docs = loader.load()
    elif suffix in {".txt", ".md"}:
        loader = TextLoader(str(path), encoding="utf-8")
        docs = loader.load()
    else:
        raise ValueError(f"Unsupported file type: {suffix}")
    for d in docs:
        d.metadata = d.metadata or {}
        d.metadata["source_file"] = path.name
    return docs

def chunk_docs(docs: List[Document]) -> List[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150)
    chunks = splitter.split_documents(docs)
    # add a simple chunk index for citation friendliness
    for i, ch in enumerate(chunks):
        ch.metadata = ch.metadata or {}
        ch.metadata.setdefault("chunk_index", i)
    return chunks

def ingest_paths(paths: List[str]) -> Dict[str, Any]:
    all_docs = []
    for p in paths:
        path = Path(p)
        if not path.exists():
            raise FileNotFoundError(p)
        docs = load_file(path)
        chunks = chunk_docs(docs)
        res = add_documents(chunks, doc_name=path.name, source_path=str(path))
        all_docs.append({"path": str(path), **res})
    return {"ingested": all_docs}
