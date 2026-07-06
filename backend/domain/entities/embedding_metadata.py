import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class EmbeddingMetadata:
    id: uuid.UUID
    chunk_id: uuid.UUID
    vector_id: str
    collection_name: str
    embedding_model: str
    embedding_dimension: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class EmbeddingMetadataInput:
    chunk_id: uuid.UUID
    vector_id: str
    collection_name: str
    embedding_model: str
    embedding_dimension: int
