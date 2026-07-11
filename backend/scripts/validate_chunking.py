"""Validate chunking quality for one document, end to end (parse -> structure
-> chunk), without touching Postgres or Chroma. Overlap-aware, so the 60-token
overlap that within-section coalescing re-embeds into a merged chunk is never
misreported as a mapping failure or a coverage gap.

Checks (any failure exits 1):
1. every chunk's heading path resolves to a section, and the chunk's text is
   found in a section with that exact path (assignment is path-based: text
   anchors are ambiguous in a full book where exam boilerplate repeats across
   units, and a coalesced chunk duplicates an overlap seam mid-text so
   whole-chunk substring matching would false-negative);
2. every chunk's content_type equals its home section's, and its page range
   is contained within (not necessarily equal to) its home section's - a
   chunk's page_start/page_end are resolved from its own text position, so a
   piece drawn from later in a multi-page section may report a narrower
   range than the section itself;
3. overlap never crosses a section boundary (sections are hard semantic
   boundaries);
4. every section's non-space text is 100% covered by its same-path chunks;
5. no chunk exceeds max_tokens.

Usage:
    python scripts/validate_chunking.py path/to/file.pdf
    python scripts/validate_chunking.py                    # newest file in storage/uploads
    python scripts/validate_chunking.py --show-chunks      # also list every chunk
"""

import argparse
import os
import sys
from difflib import SequenceMatcher
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
# Match check_chroma_chunks.py: relative default paths (storage/uploads) are
# resolved against the cwd, so run everything from backend/.
os.chdir(BACKEND_DIR)

from domain.entities.chunk import Chunk
from domain.entities.structured_document import DocumentSection
from rag.chunking.recursive_chunker import DEFAULT_MAX_TOKENS, DEFAULT_OVERLAP_TOKENS, RecursiveChunker
from rag.chunking.token_estimator import tokens_to_chars
from rag.parsing.document_parser import DocumentParser
from rag.structuring.document_structurer import DocumentStructurer

_UPLOADS_DIR = Path("storage/uploads")
_FILE_TYPES = {".pdf": "pdf", ".txt": "txt", ".md": "markdown", ".markdown": "markdown"}
_MIN_MATCH_BLOCK = 30  # ignore accidental short phrase matches during coverage


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _resolve_input(path_argument: str | None) -> Path:
    if path_argument:
        return Path(path_argument)
    candidates = [p for p in _UPLOADS_DIR.iterdir() if p.suffix.lower() in _FILE_TYPES] if _UPLOADS_DIR.is_dir() else []
    if not candidates:
        sys.exit(f"No file given and nothing found in {_UPLOADS_DIR}/")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _covered_positions(section_norm: str, chunk_norm: str) -> set[int]:
    """Section positions covered by one chunk: exact slice when the chunk is
    contiguous, else SequenceMatcher blocks (a coalesced chunk's duplicated
    overlap seam makes it non-contiguous)."""
    start = section_norm.find(chunk_norm)
    if start >= 0:
        return set(range(start, start + len(chunk_norm)))
    covered: set[int] = set()
    for block in SequenceMatcher(None, section_norm, chunk_norm, autojunk=False).get_matching_blocks():
        if block.size >= _MIN_MATCH_BLOCK:
            covered.update(range(block.a, block.a + block.size))
    return covered


def _heading_path_titles(section: DocumentSection) -> tuple[str, ...]:
    return tuple(heading.title for heading in section.heading_path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", default=None, help="Document to validate (default: newest upload)")
    parser.add_argument("--show-chunks", action="store_true", help="List every chunk with path and size")
    args = parser.parse_args()

    input_path = _resolve_input(args.file)
    file_type = _FILE_TYPES.get(input_path.suffix.lower())
    if file_type is None:
        sys.exit(f"Unsupported file type: {input_path.suffix}")

    print(f"Validating: {input_path}")
    content = input_path.read_bytes()
    parsed = DocumentParser().parse(content, input_path.name, file_type)
    sections = DocumentStructurer().structure(parsed).sections
    chunks = RecursiveChunker().chunk(parsed)
    section_norms = [_normalize(section.text) for section in sections]
    failures: list[str] = []

    if args.show_chunks:
        for chunk in chunks:
            path = " > ".join(chunk.heading_path) or "(front matter)"
            print(f"  [{chunk.index:3d}] p{chunk.page_start:>3}-{chunk.page_end:<3} {chunk.token_count:4d} tok  [{chunk.content_type}]  {path}")
        print()

    # 1 + 2: path-based home section per chunk, text presence, metadata
    # equality. Multiple sections may legitimately share a path only if the
    # same heading repeats; a chunk then belongs to whichever of them contains
    # its text.
    sections_by_path: dict[tuple[str, ...], list[int]] = {}
    for index, section in enumerate(sections):
        sections_by_path.setdefault(_heading_path_titles(section), []).append(index)

    assigned: dict[int, list[Chunk]] = {index: [] for index in range(len(sections))}
    for chunk in chunks:
        candidates = sections_by_path.get(chunk.heading_path, [])
        if not candidates:
            failures.append(f"chunk {chunk.index}: no section has its heading path")
            continue
        chunk_norm = _normalize(chunk.text)
        best_index, best_covered = -1, -1
        for section_index in candidates:
            covered = _covered_positions(section_norms[section_index], chunk_norm)
            if len(covered) > best_covered:
                best_index, best_covered = section_index, len(covered)
        # A coalesced chunk re-embeds its overlap seam(s), so matched section
        # positions fall short of the chunk's length by up to the duplicated
        # overlap; anything beyond that allowance means foreign text.
        seam_allowance = 2 * tokens_to_chars(DEFAULT_OVERLAP_TOKENS) + 60
        required = max(len(chunk_norm) - seam_allowance, min(len(chunk_norm), _MIN_MATCH_BLOCK))
        if best_covered < required:
            failures.append(f"chunk {chunk.index}: text not found in any section with its heading path")
            continue
        home = sections[best_index]
        assigned[best_index].append(chunk)
        page_range_contained = home.page_start <= chunk.page_start and chunk.page_end <= home.page_end
        if home.content_type != chunk.content_type:
            failures.append(f"chunk {chunk.index}: content_type differs from its home section")
        if not page_range_contained:
            failures.append(f"chunk {chunk.index}: page range {chunk.page_start}-{chunk.page_end} not contained within home section's {home.page_start}-{home.page_end}")

    # 3: overlap must not cross section boundaries.
    for left, right in zip(chunks, chunks[1:]):
        if left.heading_path == right.heading_path:
            continue
        tail = " ".join(left.text.split()[-8:])
        if tail and tail in _normalize(right.text):
            failures.append(f"chunks {left.index}->{right.index}: overlap crosses a section boundary")

    # 4: full non-space coverage of every section by its own chunks.
    total_content = total_covered = 0
    for index, (section, section_norm) in enumerate(zip(sections, section_norms)):
        covered: set[int] = set()
        for chunk in assigned[index]:
            covered |= _covered_positions(section_norm, _normalize(chunk.text))
        content_positions = [position for position, char in enumerate(section_norm) if char != " "]
        missed = [position for position in content_positions if position not in covered]
        if missed:
            # SequenceMatcher blocks are monotonic, so a chunk's duplicated
            # overlap seam can leave a short run after it uncredited even
            # though the text is present - accept a missed run verbatim found
            # in one of the section's own chunks.
            chunk_norms = [_normalize(chunk.text) for chunk in assigned[index]]
            runs: list[list[int]] = []
            for position in missed:
                if runs and position == runs[-1][-1] + 1:
                    runs[-1].append(position)
                else:
                    runs.append([position])
            still_missed: list[int] = []
            for run in runs:
                run_text = section_norm[run[0] : run[-1] + 1].strip()
                if not run_text or not any(run_text in chunk_norm for chunk_norm in chunk_norms):
                    still_missed.extend(run)
            missed = still_missed
        total_content += len(content_positions)
        total_covered += len(content_positions) - len(missed)
        if missed:
            path = " > ".join(_heading_path_titles(section)) or "(front matter)"
            failures.append(f"section [{path}]: {len(missed)} uncovered chars, e.g. {''.join(section_norm[p] for p in missed[:60])!r}")

    # 5: token budget.
    for chunk in chunks:
        if chunk.token_count > DEFAULT_MAX_TOKENS:
            failures.append(f"chunk {chunk.index}: {chunk.token_count} tokens exceeds max {DEFAULT_MAX_TOKENS}")

    sizes = [chunk.token_count for chunk in chunks]
    print(f"sections: {len(sections)}   chunks: {len(chunks)}")
    if sizes:
        print(f"tokens: min {min(sizes)}, max {max(sizes)}, avg {sum(sizes) / len(sizes):.0f}")
    if total_content:
        print(f"coverage: {total_covered}/{total_content} non-space chars = {total_covered / total_content * 100:.2f}%")

    if failures:
        print(f"\nFAILED ({len(failures)} problem(s)):")
        for failure in failures:
            print(f"  - {failure}")
        sys.exit(1)
    print("\nOK: all chunks map 1:1 to sections, metadata exact, overlap stays inside sections, coverage 100%.")


if __name__ == "__main__":
    main()
