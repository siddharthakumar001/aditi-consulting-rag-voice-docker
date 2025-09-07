"""FastAPI app: admin endpoints, chat, and TTS routes."""
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List
from pathlib import Path
import shutil, os, time, io

from fastapi.security import HTTPBasic, HTTPBasicCredentials

from .config import settings
from .ingest import ingest_paths, SUPPORTED
from .vectorstore import list_documents, delete_document
from .graph import RAGState, build_graph
from .tts import synthesize, get_persona_voices, set_persona_voices

app = FastAPI(title="Aditi Consulting RAG", version="0.3.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prebuild graph once
GRAPH = build_graph()

class ChatTurn(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    history: List[ChatTurn] = []

@app.get("/api/health")
def health():
    return {"status": "ok", "time": int(time.time())}

# ---- Admin auth (HTTP Basic) ----
security = HTTPBasic()
def _check_admin(credentials: HTTPBasicCredentials = Depends(security)):
    if credentials.username != settings.ADMIN_USERNAME or credentials.password != settings.ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Invalid admin credentials")

# ---- Admin: documents ----
@app.post("/api/admin/upload")
async def admin_upload(files: List[UploadFile] = File(...), _: None = Depends(_check_admin)):
    saved_paths = []
    upload_dir = Path("uploads")
    upload_dir.mkdir(exist_ok=True)
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in SUPPORTED:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
        dest = upload_dir / f.filename
        with dest.open("wb") as out:
            shutil.copyfileobj(f.file, out)
        saved_paths.append(str(dest))
    result = ingest_paths(saved_paths)
    return {"ok": True, **result}

@app.get("/api/admin/docs")
def admin_list_docs(_: None = Depends(_check_admin)):
    return list_documents()

@app.delete("/api/admin/docs/{doc_id}")
def admin_delete_doc(doc_id: str, _: None = Depends(_check_admin)):
    result = delete_document(doc_id)
    return {"ok": True, **result}

# ---- Admin: TTS config ----
class TTSConfigUpdate(BaseModel):
    provider: str | None = None
    voices: dict[str, str] | None = None  # {"parvati": "<voice>", "aavash": "<voice>"}

@app.get("/api/admin/tts")
def admin_get_tts(_: None = Depends(_check_admin)):
    provider, voices = get_persona_voices()
    return {"provider": provider, "voices": voices}

@app.put("/api/admin/tts")
def admin_set_tts(update: TTSConfigUpdate, _: None = Depends(_check_admin)):
    return set_persona_voices(update.provider, update.voices)

# ---- TTS synthesis ----
class TTSRequest(BaseModel):
    text: str
    persona: str  # "parvati" | "aavash"

@app.post("/api/tts")
def tts(req: TTSRequest):
    audio = synthesize(req.text, req.persona)
    return StreamingResponse(io.BytesIO(audio), media_type="audio/mpeg")

# ---- Chat ----
@app.post("/api/chat")
def chat(req: ChatRequest):
    try:
        state = RAGState(question=req.message, history=[t.model_dump() for t in req.history])
        out = GRAPH.invoke(state)

        # GRAPH.invoke may return a dataclass/object with attribute access or a dict-like
        # AddableValuesDict. Be robust when extracting the final answer.
        answer = None
        try:
            if hasattr(out, "answer"):
                answer = out.answer
            elif isinstance(out, dict):
                answer = out.get("answer")
            else:
                # generic getter for objects exposing .get
                getter = getattr(out, "get", None)
                if callable(getter):
                    answer = getter("answer")
        except Exception:
            answer = None

        if not answer:
            # If graph returned but no answer field, attempt a retrieval-only fallback
            try:
                from .vectorstore import vector_store
                retriever = vector_store().as_retriever(search_type="mmr", search_kwargs={"k": settings.TOP_K})
                docs = retriever.get_relevant_documents(req.message)
                if docs:
                    context_blocks = []
                    for d in docs[: settings.TOP_K]:
                        src = d.metadata.get("source_file") or d.metadata.get("source_name") or "unknown"
                        pg = d.metadata.get("page", d.metadata.get("chunk", d.metadata.get("chunk_index", "?")))
                        context_blocks.append(f"({src}#{pg}) {d.page_content}")
                    context_text = "\n\n".join(context_blocks)
                    return {"answer": "LLM currently unavailable or returned no answer. Returning retrieved context instead.", "context": context_text}
                else:
                    return {"answer": "LLM currently unavailable and no context found. Please try again later."}
            except Exception as e2:
                import logging
                logging.getLogger("app").exception("Fallback retrieval failed: %s", e2)
                raise HTTPException(status_code=500, detail="Internal server error")

        return {"answer": answer}
    except Exception as e:
        msg = str(e)
        # If this looks like an OpenAI/LLM auth or API error, attempt a retrieval-only fallback
        if "openai authentication failed" in msg.lower() or "openai api error" in msg.lower() or "api_key" in msg.lower() or "authentication" in msg.lower() or "openai client" in msg.lower():
            try:
                # Lazy import to avoid circular import issues
                from .vectorstore import vector_store
                retriever = vector_store().as_retriever(search_type="mmr", search_kwargs={"k": settings.TOP_K})
                docs = retriever.get_relevant_documents(req.message)
                if docs:
                    context_blocks = []
                    for d in docs[: settings.TOP_K]:
                        src = d.metadata.get("source_file") or d.metadata.get("source_name") or "unknown"
                        pg = d.metadata.get("page", d.metadata.get("chunk", d.metadata.get("chunk_index", "?")))
                        context_blocks.append(f"({src}#{pg}) {d.page_content}")
                    context_text = "\n\n".join(context_blocks)
                    return {"answer": "LLM currently unavailable. Returning retrieved context instead.", "context": context_text}
                else:
                    return {"answer": "LLM currently unavailable and no context found. Please try again later."}
            except Exception as e2:
                import logging
                logging.getLogger("app").exception("Fallback retrieval failed: %s", e2)
                raise HTTPException(status_code=500, detail="Internal server error")

        # Log unexpected exceptions and return a generic 500
        import traceback, logging
        logging.getLogger("app").exception("Unhandled exception in /api/chat: %s", msg)
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/")
def root():
    return {"message": "Aditi Consulting RAG API. Use /api/health | /api/chat | /api/admin/*"}
