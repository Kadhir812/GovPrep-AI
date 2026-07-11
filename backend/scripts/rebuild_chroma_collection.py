"""Rebuild the Chroma collection in place from its own live records.

Why this exists: hnswlib never physically removes deleted vectors - every
document delete leaves a tombstone node in the persisted HNSW graph. After
enough delete/re-upload cycles the graph is mostly tombstones and searches
fail with "RuntimeError: Cannot return the results in a contiguous 2D array.
Probably ef or M is too small" even for tiny n_results, while collection.get()
still works fine. Rebuilding (fetch live records -> drop collection ->
recreate -> re-add) is the only way to purge tombstones.

Best run while the API server is stopped. Read-only towards Postgres.

Usage:
    python scripts/rebuild_chroma_collection.py
    python scripts/rebuild_chroma_collection.py --dry-run   # report state, change nothing
"""

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

import chromadb
from chromadb.config import Settings as ChromaClientSettings

from core.config.settings import get_settings
from rag.retrieval.vector_index import HNSW_COLLECTION_METADATA


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Report collection state without rebuilding")
    args = parser.parse_args()

    settings = get_settings()
    client = chromadb.PersistentClient(
        path=settings.chroma_persist_dir,
        settings=ChromaClientSettings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(name=settings.chroma_collection_name)
    live_count = collection.count()
    print(f"collection {settings.chroma_collection_name!r}: {live_count} live record(s)")

    if args.dry_run:
        return

    records = collection.get(include=["documents", "metadatas", "embeddings"]) if live_count else None

    client.delete_collection(settings.chroma_collection_name)
    rebuilt = client.create_collection(
        name=settings.chroma_collection_name, metadata=HNSW_COLLECTION_METADATA
    )
    print(f"recreated collection with metadata {HNSW_COLLECTION_METADATA}")

    if records and records["ids"]:
        rebuilt.add(
            ids=records["ids"],
            embeddings=records["embeddings"],
            documents=records["documents"],
            metadatas=records["metadatas"],
        )
    print(f"re-added {rebuilt.count()} record(s)")

    if rebuilt.count():
        probe = list(records["embeddings"][0])
        result = rebuilt.query(query_embeddings=[probe], n_results=min(50, rebuilt.count()))
        print(f"verification query OK: asked min(50, count), got {len(result['ids'][0])} result(s)")


if __name__ == "__main__":
    main()
