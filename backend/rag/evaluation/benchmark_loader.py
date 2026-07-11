import json
from pathlib import Path

from domain.entities.benchmark_question import BenchmarkQuestion


def load_benchmark_questions(path: Path) -> list[BenchmarkQuestion]:
    """Reads a benchmark file (one JSON object per line):
    {"question": "...", "relevant_chunk_ids": ["...", "..."], "relevance_grades": {"...": 2}}
    `relevance_grades` is optional - omitted entirely, every listed
    relevant_chunk_id defaults to grade 1 (see BenchmarkQuestion)."""
    questions: list[BenchmarkQuestion] = []
    with path.open("r", encoding="utf-8") as file:
        for line_number, raw_line in enumerate(file, start=1):
            line = raw_line.strip()
            if not line:
                continue
            row = json.loads(line)
            if "question" not in row or "relevant_chunk_ids" not in row:
                raise ValueError(
                    f"{path}:{line_number}: benchmark entry missing required 'question'/'relevant_chunk_ids'"
                )
            questions.append(
                BenchmarkQuestion(
                    question=row["question"],
                    relevant_chunk_ids=tuple(row["relevant_chunk_ids"]),
                    relevance_grades=row.get("relevance_grades", {}),
                )
            )
    return questions
