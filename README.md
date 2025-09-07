# Aditi Consulting — Policy RAG (Docker + pgvector + Voice Personas)

An end-to-end, production-style **RAG** assistant for Aditi Consulting policies.

## Stack
- **Backend:** FastAPI + LangChain + LangGraph
- **Vector:** pgvector (Postgres) by default; Chroma available
- **Frontend:** React (Vite + Tailwind) with chat + voice input + **TTS personas**
- **Auth:** Admin via HTTP Basic (defaults below — change for prod)

## Run (Docker)
```bash
cp server/.env.example server/.env
# Optional: set OPENAI_API_KEY for LLM answers
# If using Azure TTS, set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION

docker compose up --build

# Web: http://localhost:8080
# API: http://localhost:8000
# DB:  localhost:5432 (user: rag / pass: ragpw / db: aditi_rag)
```

### Default Admin Credentials
- Username: ASIPL2485
- Password: JaiMataDi@12

## Admin Console
- **/admin** → Upload `.pdf/.txt/.md` → chunks + embeddings → pgvector
- Manage docs (list/delete)
- **Voice Personas**: choose provider (Azure/Polly/GCloud/ElevenLabs) and set voices:
  - Recommended (Azure, English-India): Parvati=`en-IN-NeerjaNeural`, Aavash=`en-IN-PrabhatNeural`
  - For ElevenLabs, paste VOICE_IDs

## Chat
- Ask policy questions; answers include `(source: file#page/chunk)`
- Select **PD Parvati** or **PD Aavash** to hear the response in that voice

## Key Server Files
- `app/config.py` — env & typed settings (LLM, vector, TTS)
- `app/ingest.py` — loaders + chunking
- `app/vectorstore.py` — pgvector/chroma adapters + registry
- `app/graph.py` — LangGraph RAG (rewrite → retrieve → generate)
- `app/tts.py` — multi-provider TTS + admin overrides
- `app/main.py` — API endpoints (chat, admin docs, TTS config, TTS synth)

## Security & Compliance
- Change admin credentials in `server/.env` for production
- Only clone/use voices with explicit consent (if using ElevenLabs or Azure CNV)
- Treat answers as assistive; verify with cited sources

## Extend
- SSO/RBAC (Okta/Entra), hybrid search + rerankers, feedback & evals, observability, cloud deployment.
