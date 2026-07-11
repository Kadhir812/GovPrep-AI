from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    upload_dir: str = "storage/uploads"
    max_upload_size_mb: int = 35
    openai_api_key: str
    embedding_model: str = "text-embedding-3-large"
    embedding_batch_size: int = 100
    embedding_max_retries: int = 3
    embedding_retry_base_delay_seconds: float = 1.0
    chroma_persist_dir: str = "storage/chroma"
    chroma_collection_name: str = "textbook_chunks"
    # Retrieval tuning - defaults match HybridRetriever/RagRetrievalService's
    # own previous hardcoded constants exactly, so moving them here changes
    # nothing about retrieval behavior, only where the values live.
    retrieval_candidate_pool_size: int = 50
    retrieval_rerank_top_k: int = 5
    retrieval_rrf_k: int = 60
    retrieval_query_expansion_enabled: bool = True
    retrieval_metadata_filtering_enabled: bool = True
    # Table-aware ingestion (docs/table-ingestion.md): detect table pages and
    # add dedicated content_type="table" chunks. Off = ingestion behaves
    # exactly as before table support existed.
    table_extraction_enabled: bool = True
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/integrations/google-calendar/callback"
    google_calendar_scopes: str = "https://www.googleapis.com/auth/calendar.readonly"
    token_encryption_key: str = ""
    cors_origins: str = "http://localhost:5173"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"


@lru_cache
def get_settings() -> Settings:
    return Settings()
