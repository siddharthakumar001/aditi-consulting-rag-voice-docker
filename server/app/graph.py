"""LangGraph RAG pipeline (rewrite → retrieve → generate).

Refactored to use official OpenAI v1 client when available and provide Redis-based
caching plus an in-process LRU cache as fallback for frequent questions.
"""
from typing import List, Dict, Optional
from langchain.schema import Document
import os
import logging
import time
from functools import lru_cache
import json
import threading
import asyncio
from dataclasses import dataclass, field

# Optional HTTPX (for async OpenAI calls)
try:
    import httpx
    HTTPX_AVAILABLE = True
except Exception:
    httpx = None
    HTTPX_AVAILABLE = False

# Import settings early so helper functions can use it
from .config import settings

logger = logging.getLogger(__name__)

# Optional imports (openai, redis). We import lazily and handle absence.
try:
    import openai
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except Exception:
    OPENAI_AVAILABLE = False

try:
    import redis
    REDIS_AVAILABLE = True
except Exception:
    REDIS_AVAILABLE = False

# Use cachetools TTLCache for in-process caching if available, else fallback to dict
try:
    from cachetools import TTLCache
    CACHETOOLS_AVAILABLE = True
except Exception:
    CACHETOOLS_AVAILABLE = False

if CACHETOOLS_AVAILABLE:
    local_cache = TTLCache(maxsize=settings.LRU_CACHE_SIZE or 1024, ttl=settings.CACHE_TTL_SECONDS or 3600)
else:
    # Simple dict fallback without TTL; acceptable for test environments
    local_cache = {}
local_cache_lock = threading.RLock()

# Helper: create a consistent cache key from question, model, and top-k snapshot
def _cache_key(prefix: str, question: str, model: str, top_k: int, docs_snapshot: Optional[str] = None) -> str:
    base = f"{prefix}:model={model}:k={top_k}:q={question}"
    if docs_snapshot:
        base += f":docs={docs_snapshot}"
    return base

# Redis helper (if configured)
_redis_client = None
if settings.REDIS_URL and REDIS_AVAILABLE:
    try:
        _redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
    except Exception as e:
        logger.warning("Unable to initialize Redis client: %s", e)
        _redis_client = None


async def _openai_chat_via_client_async(messages, temperature=0.0, max_tokens=None, stream: bool = False):
    """Async call using httpx to OpenAI REST API with optional streaming.
    This avoids coupling to synchronous client internals and works in async contexts.
    """
    api_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OpenAI authentication failed. Ensure OPENAI_API_KEY is set and valid in server/.env or the environment.")

    # If httpx is not installed, fallback to synchronous REST call executed in a thread
    if not HTTPX_AVAILABLE:
        logger.debug("httpx not available; falling back to synchronous REST call in thread")
        return await asyncio.to_thread(lambda: _call_openai_chat_rest(messages, temperature=temperature, max_tokens=max_tokens))

    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Aditi-RAG/1.0",
    }
    payload = {
        "model": settings.OPENAI_MODEL,
        "messages": messages,
        "temperature": float(temperature),
    }
    if max_tokens:
        payload["max_tokens"] = int(max_tokens)
    if stream:
        payload["stream"] = True

    # Use httpx AsyncClient for streaming and retries
    max_retries = 3
    backoff = 1.0
    for attempt in range(1, max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                if stream:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code == 401:
                            try:
                                details = (await resp.aread()).decode(errors="ignore")
                            except Exception:
                                details = ""
                            raise RuntimeError("OpenAI authentication failed. " + details)
                        if resp.status_code >= 400:
                            text = await resp.aread()
                            raise RuntimeError(f"OpenAI API error ({resp.status_code}): {text[:200]!r}")

                        # Parse SSE-like chunks beginning with "data: "
                        collected = []
                        async for raw_line in resp.aiter_lines():
                            line = raw_line.strip()
                            if not line:
                                continue
                            if line.startswith("data:"):
                                payload_text = line[len("data:"):].strip()
                                if payload_text == "[DONE]":
                                    break
                                try:
                                    obj = json.loads(payload_text)
                                    # Support both delta and full message formats
                                    choices = obj.get("choices", [])
                                    for c in choices:
                                        delta = c.get("delta", {})
                                        if delta and isinstance(delta, dict):
                                            part = delta.get("content")
                                            if part:
                                                collected.append(part)
                                        else:
                                            # try message content
                                            msg = c.get("message", {})
                                            if isinstance(msg, dict):
                                                cont = msg.get("content")
                                                if cont:
                                                    collected.append(cont)
                                except Exception:
                                    continue
                        return "".join(collected)
                else:
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code == 401:
                        try:
                            details = resp.json().get("error", {}).get("message", resp.text)
                        except Exception:
                            details = resp.text
                        raise RuntimeError("OpenAI authentication failed. " + str(details))
                    if resp.status_code != 200:
                        try:
                            details = resp.json().get("error", {}).get("message", resp.text)
                        except Exception:
                            details = resp.text
                        raise RuntimeError(f"OpenAI API error ({resp.status_code}): {details}")
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.warning("OpenAI async request exception (attempt %d/%d): %s", attempt, max_retries, e)
            if attempt == max_retries:
                raise RuntimeError(f"OpenAI request failed after {max_retries} attempts: {e}") from e
            await asyncio.sleep(backoff)
            backoff *= 2


def _openai_chat_via_client(messages, temperature=0.0, max_tokens=None):
    """Synchronous wrapper around async OpenAI caller for compatibility."""
    try:
        return asyncio.run(_openai_chat_via_client_async(messages, temperature=temperature, max_tokens=max_tokens, stream=False))
    except RuntimeError:
        # If asyncio.run fails due to running loop, try create_task approach
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Run in a new thread to avoid "event loop is running" errors
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as ex:
                fut = ex.submit(lambda: asyncio.run(_openai_chat_via_client_async(messages, temperature=temperature, max_tokens=max_tokens, stream=False)))
                return fut.result()
        else:
            return asyncio.run(_openai_chat_via_client_async(messages, temperature=temperature, max_tokens=max_tokens, stream=False))


# Keep REST sync fallback for older envs
import requests

def _call_openai_chat_rest(messages, temperature=0.0, max_tokens=None):
    api_key = settings.OPENAI_API_KEY or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OpenAI authentication failed. Ensure OPENAI_API_KEY is set and valid in server/.env or the environment.")

    url = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Aditi-RAG/1.0",
    }
    payload = {
        "model": settings.OPENAI_MODEL,
        "messages": messages,
        "temperature": float(temperature),
    }
    if max_tokens:
        payload["max_tokens"] = int(max_tokens)

    max_retries = 3
    backoff = 1.0
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
        except requests.RequestException as e:
            logger.warning("OpenAI request exception (attempt %d/%d): %s", attempt, max_retries, e)
            if attempt == max_retries:
                raise RuntimeError(f"OpenAI request failed after {max_retries} attempts: {e}") from e
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code == 401:
            try:
                details = resp.json().get("error", {}).get("message", resp.text)
            except Exception:
                details = resp.text
            raise RuntimeError("OpenAI authentication failed. Ensure OPENAI_API_KEY is set and valid in server/.env or the environment. " + str(details))

        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            logger.warning("OpenAI API returned %s (attempt %d/%d): %s", resp.status_code, attempt, max_retries, resp.text[:200])
            if attempt == max_retries:
                try:
                    details = resp.json().get("error", {}).get("message", resp.text)
                except Exception:
                    details = resp.text
                raise RuntimeError(f"OpenAI API error ({resp.status_code}) after {max_retries} attempts: {details}")
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code != 200:
            try:
                details = resp.json().get("error", {}).get("message", resp.text)
            except Exception:
                details = resp.text
            raise RuntimeError(f"OpenAI API error ({resp.status_code}): {details}")

        try:
            data = resp.json()
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            raise RuntimeError("Unexpected OpenAI response format") from e


# Remove top-level imports that can fail in lightweight test envs; import lazily where needed

@dataclass
class RAGState:
    question: str
    history: List[Dict[str, str]] = field(default_factory=list)
    rewritten: str = ""
    docs: List[Document] = field(default_factory=list)
    answer: str = ""


def _maybe_cached_get(answer_key: str, compute_fn, ttl: int = None):
    """Try to get from Redis, then in-process cache (cachetools). If miss, compute, store, and return."""
    # Redis
    if _redis_client:
        try:
            val = _redis_client.get(answer_key)
            if val:
                try:
                    obj = json.loads(val)
                    logger.debug("Cache hit (redis) for %s", answer_key)
                    return obj.get("answer") if isinstance(obj, dict) else obj
                except Exception:
                    logger.debug("Redis cache raw hit for %s", answer_key)
                    return val
        except Exception as e:
            logger.warning("Redis get failed: %s", e)
    # Local cache
    try:
        with local_cache_lock:
            if answer_key in local_cache:
                logger.debug("Cache hit (local) for %s", answer_key)
                return local_cache[answer_key]
    except Exception:
        pass

    # Miss: compute
    result = compute_fn()

    # Store in Redis if available
    if _redis_client and ttl:
        try:
            payload = {"answer": result}
            _redis_client.set(answer_key, json.dumps(payload), ex=ttl)
        except Exception as e:
            logger.warning("Redis set failed: %s", e)

    # Store in local cache
    try:
        with local_cache_lock:
            local_cache[answer_key] = result
    except Exception:
        pass

    return result


def rewrite_question(state: RAGState) -> RAGState:
    """Use recent chat turns to make the question self-contained."""
    context = ""
    for turn in state.history[-3:]:
        role = turn.get("role", "user")
        context += f"{role}: {turn.get('content','')}\n"
    messages = [
        {"role": "system", "content": "Rewrite the user's latest question to be self-contained using the chat history. Return ONLY the rewritten question."},
        {"role": "user", "content": f"History:\n{context}\n\nQuestion: {state.question}"},
    ]

    key = _cache_key("rewrite", state.question, settings.OPENAI_MODEL, settings.TOP_K)

    def compute():
        return asyncio.run(_openai_chat_via_client_async(messages, temperature=0.0, max_tokens=128, stream=False)) if HTTPX_AVAILABLE else _call_openai_chat_rest(messages, temperature=0.0, max_tokens=128)

    try:
        state.rewritten = _maybe_cached_get(key, compute, ttl=settings.CACHE_TTL_SECONDS)
    except RuntimeError as e:
        logger.warning("Rewrite failed: %s", e)
        # If rewrite fails, keep original question to allow retrieval-only fallback
        state.rewritten = state.question
    return state


def retrieve_docs(state: RAGState) -> RAGState:
    # Import vector_store lazily to avoid import-time errors in tests
    from .vectorstore import vector_store
    retriever = vector_store().as_retriever(search_type="mmr", search_kwargs={"k": settings.TOP_K})
    q = state.rewritten or state.question
    state.docs = retriever.get_relevant_documents(q)
    return state


def _docs_snapshot(docs: List[Document]) -> str:
    # Build a small fingerprint of sources and lengths to detect changes for caching
    parts = []
    for d in docs:
        src = d.metadata.get("source_file") or d.metadata.get("source_name") or "unknown"
        parts.append(f"{src}:{len(d.page_content)}")
    return "|".join(parts)


def generate_answer(state: RAGState) -> RAGState:
    system = """You are Aditi Consulting's policy assistant.
Use the provided context only. If unsure, say you don't know.
Cite sources as (source: <file>#<page_or_chunk>). Keep answers concise and respectful."""
    context_blocks = []
    for d in state.docs:
        src = d.metadata.get("source_file") or d.metadata.get("source_name") or "unknown"
        pg = d.metadata.get("page", d.metadata.get("chunk", d.metadata.get("chunk_index", "?")))
        context_blocks.append(f"({src}#{pg}) {d.page_content}")
    context_text = "\n\n".join(context_blocks) if context_blocks else "NO_CONTEXT"
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Context:\n{context_text}\n\nQuestion: {state.rewritten or state.question}"},
    ]

    docs_sig = _docs_snapshot(state.docs)
    key = _cache_key("answer", state.rewritten or state.question, settings.OPENAI_MODEL, settings.TOP_K, docs_snapshot=docs_sig)

    def compute():
        return asyncio.run(_openai_chat_via_client_async(messages, temperature=0.2, max_tokens=settings.MAX_TOKENS, stream=False)) if HTTPX_AVAILABLE else _call_openai_chat_rest(messages, temperature=0.2, max_tokens=settings.MAX_TOKENS)

    try:
        state.answer = _maybe_cached_get(key, compute, ttl=settings.CACHE_TTL_SECONDS)
    except RuntimeError as e:
        logger.warning("Generation failed: %s", e)
        # If generation fails, provide a retrieval-only summary from docs
        if state.docs:
            snippets = "\n\n".join([d.page_content[:500] for d in state.docs])
            state.answer = f"(Retrieval-only) Relevant documents found but LLM unavailable. Snippets:\n{snippets}"
        else:
            raise
    return state


def build_graph():
    # Import langgraph lazily to avoid import-time errors in test environments
    try:
        from langgraph.graph import StateGraph, END
    except Exception as e:
        raise RuntimeError("langgraph is required to build the RAG graph: %s" % e)

    g = StateGraph(RAGState)
    g.add_node("rewrite", rewrite_question)
    g.add_node("retrieve", retrieve_docs)
    g.add_node("generate", generate_answer)
    g.set_entry_point("rewrite")
    g.add_edge("rewrite", "retrieve")
    g.add_edge("retrieve", "generate")
    g.add_edge("generate", END)
    return g.compile()
