import chromadb
from chromadb.config import Settings as ChromaClientSettings

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.vector_index import IVectorIndex


class ChromaVectorIndex(IVectorIndex):
    """Read side of the embedded ChromaDB store (see
    repositories/chroma/chroma_vector_store.py for the write side). Points at
    the same persist_dir/collection_name, so it searches exactly what the
    ingestion pipeline wrote."""

    def __init__(
        self,
        persist_dir: str,
        collection_name: str,
        client: chromadb.ClientAPI | None = None,
    ) -> None:
        self._client = client or chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaClientSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(name=collection_name)

    def search(self, query_embedding: list[float], top_k: int) -> list[ScoredChunk]:
        if top_k <= 0 or self._collection.count() == 0:
            return []

        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
        ids = result["ids"][0]
        documents = result["documents"][0]
        metadatas = result["metadatas"][0]
        distances = result["distances"][0]

        return [
            ScoredChunk(chunk_id=chunk_id, text=text, metadata=dict(metadata), score=_distance_to_score(distance))
            for chunk_id, text, metadata, distance in zip(ids, documents, metadatas, distances)
        ]

    def get_all(self) -> list[IndexedChunk]:
        result = self._collection.get(include=["documents", "metadatas"])
        return [
            IndexedChunk(id=chunk_id, text=text, metadata=dict(metadata))
            for chunk_id, text, metadata in zip(result["ids"], result["documents"], result["metadatas"])
        ]


def _distance_to_score(distance: float) -> float:
    """Generic, space-agnostic distance-to-similarity conversion (works for
    Chroma's default L2 space without assuming embeddings are unit-normalized).
    Only used for display - HybridRetriever's fusion uses rank position, not
    this raw value, since vector distance and BM25 score live on unrelated
    scales (see hybrid_retriever.py)."""
    return 1.0 / (1.0 + distance)
