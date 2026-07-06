"""Inspect what's actually stored in the Chroma vector store - total count,
and per-chunk id/document_id/section/heading/content_type/page range/text
snippet (and optionally the embedding vector itself). Read-only; does not
touch Postgres.

Usage:
    python scripts/check_chroma_chunks.py
    python scripts/check_chroma_chunks.py --document-id <uuid>
    python scripts/check_chroma_chunks.py --limit 50 --show-embedding
"""

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
# Settings.model_config's env_file=".env" and chroma_persist_dir="storage/chroma"
# are both relative to the process's cwd, not this file's location - chdir so
# the script works the same run from backend/, backend/scripts/, or anywhere else.
os.chdir(BACKEND_DIR)

import chromadb
from chromadb.config import Settings as ChromaClientSettings

from core.config.settings import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--document-id", default=None, help="Only show chunks for this document id")
    parser.add_argument("--limit", type=int, default=20, help="Max chunks to print (default 20)")
    parser.add_argument("--show-embedding", action="store_true", help="Print embedding dim + first 5 values")
    args = parser.parse_args()

    settings = get_settings()
    client = chromadb.PersistentClient(
        path=settings.chroma_persist_dir,
        settings=ChromaClientSettings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(name=settings.chroma_collection_name)

    total = collection.count()
    print(f"Collection: {settings.chroma_collection_name!r} at {settings.chroma_persist_dir!r}")
    print(f"Total chunks stored: {total}\n")

    if total == 0:
        return

    include = ["documents", "metadatas"] + (["embeddings"] if args.show_embedding else [])
    where = {"document_id": args.document_id} if args.document_id else None
    result = collection.get(where=where, limit=args.limit, include=include)

    ids = result["ids"]
    documents = result.get("documents") or [None] * len(ids)
    metadatas = result.get("metadatas") or [{}] * len(ids)
    embeddings = result.get("embeddings") if args.show_embedding else None

    print(f"Showing {len(ids)} chunk(s){' for document ' + args.document_id if args.document_id else ''}:\n")
    for i, chunk_id in enumerate(ids):
        meta = metadatas[i] or {}
        text = (documents[i] or "").replace("\n", " ")
        snippet = text[:120] + ("…" if len(text) > 120 else "")

        print(f"[{i}] id={chunk_id}")
        print(f"    document_id={meta.get('document_id')}  content_type={meta.get('content_type')}")
        print(f"    unit={meta.get('unit')!r}  section={meta.get('section')!r}  heading={meta.get('heading')!r}")
        print(f"    pages={meta.get('page_start')}-{meta.get('page_end')}  tokens={meta.get('token_count')}")
        print(f"    text: {snippet}")
        if embeddings is not None:
            vector = embeddings[i]
            print(f"    embedding: dim={len(vector)} first5={list(vector[:5])}")
        print()


if __name__ == "__main__":
    main()
