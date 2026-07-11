import chromadb
from chromadb.api.types import Where
from chromadb.config import Settings as ChromaClientSettings

from domain.entities.indexed_chunk import IndexedChunk
from domain.entities.metadata_filter import MetadataFilter
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.vector_index import IVectorIndex

# Chroma's default hnsw:search_ef of 10 makes graph traversal give up before
# finding k live neighbours once deletes accumulate tombstones in the segment
# (hnswlib then raises "Cannot return the results in a contiguous 2D array").
# Applied on collection creation only; must match chroma_vector_store.py.
HNSW_COLLECTION_METADATA = {"hnsw:search_ef": 100}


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
        self._collection = self._client.get_or_create_collection(
            name=collection_name, metadata=HNSW_COLLECTION_METADATA
        )

    def search(
        self, query_embedding: list[float], top_k: int, metadata_filter: MetadataFilter | None = None
    ) -> list[ScoredChunk]:
        stored_count = self._collection.count()
        if top_k <= 0 or stored_count == 0:
            return []

        result = self._collection.query(
            query_embeddings=[query_embedding],
            # Never ask for more neighbours than exist: candidate_pool_size (50)
            # regularly exceeds a small collection's size.
            n_results=min(top_k, stored_count),
            where=_to_chroma_where(metadata_filter),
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

    def count(self) -> int:
        return self._collection.count()


def _to_chroma_where(metadata_filter: MetadataFilter | None) -> Where | None:
    """Translate a backend-independent MetadataFilter into Chroma's native
    `where` syntax - the only place that syntax appears. chromadb 0.5.23
    requires a `where` dict to have exactly one top-level key, so a
    single-field filter is passed through as-is, and multiple fields are
    combined with the explicit `$and` operator it requires for that case.
    `is_in` entries map onto Chroma's native `$in` operator."""
    if metadata_filter is None or metadata_filter.is_empty():
        return None

    conditions: list[Where] = [{key: value} for key, value in metadata_filter.equals.items()]
    conditions.extend({key: {"$in": list(values)}} for key, values in metadata_filter.is_in.items())
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def _distance_to_score(distance: float) -> float:
    """Generic, space-agnostic distance-to-similarity conversion (works for
    Chroma's default L2 space without assuming embeddings are unit-normalized).
    Only used for display - HybridRetriever's fusion uses rank position, not
    this raw value, since vector distance and BM25 score live on unrelated
    scales (see hybrid_retriever.py)."""
    return 1.0 / (1.0 + distance)
