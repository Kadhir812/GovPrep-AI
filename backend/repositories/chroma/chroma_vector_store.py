import chromadb
from chromadb.config import Settings as ChromaClientSettings

from core.exceptions.vector_store import VectorStoreError
from domain.entities.vector_record import VectorRecord
from domain.interfaces.vector_store import IVectorStore


class ChromaVectorStore(IVectorStore):
    """Embedded (in-process) ChromaDB store. A single PersistentClient writes
    to a local directory - no separate server process required. Each record's
    embedding, display text, and filter metadata are stored together under one
    id, so a caller never has to keep parallel lists in sync."""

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

    def insert(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        try:
            self._collection.add(
                ids=[record.id for record in records],
                embeddings=[record.embedding for record in records],
                documents=[record.text for record in records],
                metadatas=[dict(record.metadata) for record in records],
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to insert {len(records)} vector record(s)") from exc

    def update(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        try:
            self._collection.update(
                ids=[record.id for record in records],
                embeddings=[record.embedding for record in records],
                documents=[record.text for record in records],
                metadatas=[dict(record.metadata) for record in records],
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to update {len(records)} vector record(s)") from exc

    def delete(self, ids: list[str]) -> None:
        if not ids:
            return
        try:
            self._collection.delete(ids=list(ids))
        except Exception as exc:
            raise VectorStoreError(f"Failed to delete {len(ids)} vector record(s)") from exc
