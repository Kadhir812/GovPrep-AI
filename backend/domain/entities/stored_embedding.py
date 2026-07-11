from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StoredEmbedding:
    """One already-stored vector, as needed for embedding reuse during
    re-indexing: the fingerprint of the exact text that was embedded
    (`embed_text_hash`, empty for records written before fingerprinting
    existed - those are never reusable), the vector itself, and which model
    produced it (so reused vectors keep honest provenance)."""

    vector_id: str
    embed_text_hash: str
    embedding: list[float]
    embedding_model: str
