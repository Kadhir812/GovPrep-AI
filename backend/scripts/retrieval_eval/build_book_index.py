import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from statistics import mean

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from rag.chunking.recursive_chunker import RecursiveChunker
from rag.embeddings.contextual_embedding import BookMetadata, apply_contextual_embedding, build_chunk_metadata
from rag.parsing.document_parser import DocumentParser


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build a local chunk index artifact for retrieval evaluation.")
    parser.add_argument("--pdf", required=True, type=Path, help="Path to the textbook PDF.")
    parser.add_argument("--out", required=True, type=Path, help="Output directory for index artifacts.")
    parser.add_argument("--board", default="Samacheer Kalvi")
    parser.add_argument("--grade", default="11")
    parser.add_argument("--subject", default="Political Science")
    parser.add_argument("--medium", default="English")
    parser.add_argument("--edition", default="2024 Edition")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = _build_arg_parser().parse_args()
    pdf_path = args.pdf.resolve()
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    content = pdf_path.read_bytes()
    parsed = DocumentParser().parse(content=content, filename=pdf_path.name, file_type="pdf")
    chunks = RecursiveChunker().chunk(parsed)

    book = BookMetadata(
        board=args.board,
        grade=args.grade,
        subject=args.subject,
        medium=args.medium,
        edition=args.edition,
    )
    contextual_chunks = apply_contextual_embedding(chunks, book)

    rows: list[dict] = []
    for chunk in contextual_chunks:
        rows.append(
            {
                "index": chunk.index,
                "text": chunk.text,
                "embed_text": chunk.embed_text,
                "metadata": build_chunk_metadata(chunk, book),
                "unit": chunk.unit,
                "section": chunk.section,
                "heading": chunk.heading,
                "heading_path": list(chunk.heading_path),
                "content_type": chunk.content_type,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "token_count": chunk.token_count,
            }
        )

    token_counts = [chunk.token_count for chunk in contextual_chunks]
    content_types: dict[str, int] = {}
    units: dict[str, int] = {}
    for chunk in contextual_chunks:
        content_types[chunk.content_type] = content_types.get(chunk.content_type, 0) + 1
        if chunk.unit:
            units[chunk.unit] = units.get(chunk.unit, 0) + 1

    summary = {
        "source_pdf": str(pdf_path),
        "source_sha256": _sha256(content),
        "book": asdict(book),
        "pages": parsed.metadata.total_pages,
        "chunks": len(contextual_chunks),
        "token_count": {
            "min": min(token_counts) if token_counts else 0,
            "max": max(token_counts) if token_counts else 0,
            "average": round(mean(token_counts), 2) if token_counts else 0,
        },
        "content_types": dict(sorted(content_types.items())),
        "units": dict(sorted(units.items())),
        "artifacts": {
            "chunks_jsonl": str(out_dir / "chunks.jsonl"),
            "summary_json": str(out_dir / "summary.json"),
        },
    }

    _write_jsonl(out_dir / "chunks.jsonl", rows)
    _write_json(out_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
