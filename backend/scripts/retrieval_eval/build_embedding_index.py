import argparse
import json
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from domain.entities.chunk import Chunk
from rag.embeddings.openai_embedding_service import OpenAIEmbeddingService


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Embed local chunk artifacts without ChromaDB.")
    parser.add_argument("--chunks", required=True, type=Path, help="Path to chunks.jsonl from build_book_index.py.")
    parser.add_argument("--out", required=True, type=Path, help="Output embeddings JSONL path.")
    parser.add_argument("--model", default="text-embedding-3-large")
    parser.add_argument("--dimensions", default=1024, type=int)
    parser.add_argument("--batch-size", default=100, type=int)
    return parser


def _read_chunks(path: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            row = json.loads(line)
            chunks.append(
                Chunk(
                    index=row["index"],
                    text=row["text"],
                    embed_text=row["embed_text"],
                    unit=row["unit"],
                    section=row["section"],
                    heading=row["heading"],
                    heading_path=tuple(row["heading_path"]),
                    content_type=row["content_type"],
                    page_start=row["page_start"],
                    page_end=row["page_end"],
                    token_count=row["token_count"],
                )
            )
    return chunks


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = _build_arg_parser().parse_args()
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is not set. Set it before building the embedding index.")

    chunks = _read_chunks(args.chunks.resolve())
    service = OpenAIEmbeddingService(
        api_key=api_key,
        model=args.model,
        dimensions=args.dimensions,
        batch_size=args.batch_size,
        show_progress=True,
    )
    embeddings = service.embed(chunks)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as file:
        for embedding in embeddings:
            file.write(
                json.dumps(
                    {
                        "chunk_index": embedding.chunk_index,
                        "model": embedding.model,
                        "dimensions": args.dimensions,
                        "vector": embedding.vector,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    print(
        json.dumps(
            {
                "chunks_embedded": len(embeddings),
                "model": args.model,
                "dimensions": args.dimensions,
                "out": str(args.out.resolve()),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
