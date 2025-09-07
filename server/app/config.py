"""App configuration loader (env -> typed Settings)."""
from pydantic import BaseModel
from dotenv import load_dotenv
import os

load_dotenv()

class Settings(BaseModel):
    # Core
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "http://localhost:8080")

    # Admin basic auth
    ADMIN_USERNAME: str = os.getenv('ADMIN_USERNAME', 'ASIPL2485')
    ADMIN_PASSWORD: str = os.getenv('ADMIN_PASSWORD', 'JaiMataDi@12')

    # Vector backends
    VECTOR_BACKEND: str = os.getenv('VECTOR_BACKEND', 'pgvector')
    VECTOR_DIR: str = os.getenv("VECTOR_DIR", "./vectorstore")

    PG_HOST: str = os.getenv('PG_HOST', 'pgvector')
    PG_PORT: int = int(os.getenv('PG_PORT', '5432'))
    PG_DB: str = os.getenv('PG_DB', 'aditi_rag')
    PG_USER: str = os.getenv('PG_USER', 'rag')
    PG_PASSWORD: str = os.getenv('PG_PASSWORD', 'ragpw')
    PG_COLLECTION: str = os.getenv('PG_COLLECTION', 'aditi_policies')

    # Embeddings
    EMBEDDING_BACKEND: str = os.getenv("EMBEDDING_BACKEND", "local")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    # LLM
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai")
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    MAX_TOKENS: int = int(os.getenv("MAX_TOKENS", "500"))
    TOP_K: int = int(os.getenv("TOP_K", "4"))

    # Caching / Redis
    # If REDIS_URL is provided, Redis will be used for shared caching across instances.
    REDIS_URL: str | None = os.getenv("REDIS_URL")
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "3600"))
    # In-process LRU cache size
    LRU_CACHE_SIZE: int = int(os.getenv("LRU_CACHE_SIZE", "1024"))

    # TTS (Text-to-Speech)
    TTS_PROVIDER: str = os.getenv("TTS_PROVIDER", "azure")
    TTS_VOICE_PARVATI: str = os.getenv("TTS_VOICE_PARVATI", "en-IN-NeerjaNeural")
    TTS_VOICE_AAVASH: str = os.getenv("TTS_VOICE_AAVASH", "en-IN-PrabhatNeural")
    AZURE_SPEECH_KEY: str | None = os.getenv("AZURE_SPEECH_KEY")
    AZURE_SPEECH_REGION: str | None = os.getenv("AZURE_SPEECH_REGION")
    ELEVENLABS_API_KEY: str | None = os.getenv("ELEVENLABS_API_KEY")

settings = Settings()
# Export OPENAI_API_KEY into the process environment so libraries (e.g. langchain_openai / openai)
# that read OPENAI_API_KEY from os.environ will find the key when the container starts.
if settings.OPENAI_API_KEY:
    # Use direct assignment so the environment variable is present for imported libraries
    os.environ["OPENAI_API_KEY"] = settings.OPENAI_API_KEY
