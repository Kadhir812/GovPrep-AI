"""Backfill `subject` into existing Chroma chunk metadata without re-ingesting.

Chunks ingested before subject metadata existed (docs/subject-metadata.md)
have no `subject` field, so they are invisible to subject filtering and the
GET /study/subjects catalog. For single-subject books the subject derives
purely from the filename (`infer_book_subject`), so a metadata-only update
suffices - no re-parsing, no re-embedding, no API credits.

Multi-subject books (Classes 6-10 Social Science) are skipped with a warning:
their per-chapter subjects need divider detection over the parsed text, which
only a real re-ingestion performs.

Reads document filenames from Postgres (read-only), writes Chroma metadata in
place. Restart the API server afterwards: the process-level BM25 index and
subject-catalog caches are keyed by chunk *count*, which this script does not
change, so a running server would keep serving the stale pre-backfill
metadata until restarted.

Usage:
    python scripts/backfill_subject_metadata.py --dry-run   # report, change nothing
    python scripts/backfill_subject_metadata.py
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

import chromadb
from chromadb.config import Settings as ChromaClientSettings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from core.config.settings import get_settings
from rag.structuring.subject_rules import infer_book_subject

_UPDATE_BATCH_SIZE = 500


async def _document_filenames(database_url: str) -> dict[str, str]:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            rows = await connection.execute(text("SELECT id, filename FROM documents"))
            return {str(row.id): row.filename for row in rows}
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Report planned updates without writing")
    args = parser.parse_args()

    settings = get_settings()
    filenames = asyncio.run(_document_filenames(settings.database_url))
    print(f"documents in Postgres: {len(filenames)}")

    client = chromadb.PersistentClient(
        path=settings.chroma_persist_dir,
        settings=ChromaClientSettings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(name=settings.chroma_collection_name)
    records = collection.get(include=["metadatas"])
    print(f"chunks in Chroma: {len(records['ids'])}")

    update_ids: list[str] = []
    update_metadatas: list[dict] = []
    skipped_multi_subject: set[str] = set()
    skipped_unknown_document: set[str] = set()
    already_tagged = 0

    for chunk_id, metadata in zip(records["ids"], records["metadatas"]):
        if metadata.get("subject"):
            already_tagged += 1
            continue
        document_id = str(metadata.get("document_id", ""))
        filename = filenames.get(document_id)
        if filename is None:
            skipped_unknown_document.add(document_id)
            continue
        profile = infer_book_subject(filename)
        if profile.multi_subject:
            # Per-chapter subjects need divider detection over parsed text -
            # only a real re-ingestion can do that correctly.
            skipped_multi_subject.add(filename)
            continue
        update_ids.append(chunk_id)
        update_metadatas.append({**metadata, "subject": profile.default_subject})

    print(f"already tagged: {already_tagged}")
    print(f"to update: {len(update_ids)}")
    for filename in sorted(skipped_multi_subject):
        print(f"SKIPPED (multi-subject, re-ingest instead): {filename}")
    for document_id in sorted(skipped_unknown_document):
        print(f"SKIPPED (document id not in Postgres): {document_id}")

    if args.dry_run or not update_ids:
        return

    for start in range(0, len(update_ids), _UPDATE_BATCH_SIZE):
        batch_ids = update_ids[start : start + _UPDATE_BATCH_SIZE]
        batch_metadatas = update_metadatas[start : start + _UPDATE_BATCH_SIZE]
        collection.update(ids=batch_ids, metadatas=batch_metadatas)
    print(f"updated {len(update_ids)} chunk(s)")

    verification = collection.get(ids=update_ids[:5], include=["metadatas"])
    for chunk_id, metadata in zip(verification["ids"], verification["metadatas"]):
        print(f"verify {chunk_id}: subject={metadata.get('subject')!r}")
    print("Done. Restart the API server so cached BM25/subject-catalog data is rebuilt.")


if __name__ == "__main__":
    main()
