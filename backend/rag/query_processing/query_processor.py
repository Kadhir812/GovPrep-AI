from domain.entities.processed_query import ProcessedQuery
from domain.interfaces.query_processor import IQueryProcessor
from rag.query_processing.abbreviations import DEFAULT_ABBREVIATIONS
from rag.query_processing.keyword_extractor import extract_keywords
from rag.query_processing.normalizer import normalize_text


class QueryProcessor(IQueryProcessor):
    def __init__(self, abbreviations: dict[str, str] | None = None) -> None:
        self._abbreviations = dict(abbreviations) if abbreviations is not None else dict(DEFAULT_ABBREVIATIONS)

    def process(self, query: str) -> ProcessedQuery:
        normalized_query = normalize_text(query, self._abbreviations)
        keywords = tuple(extract_keywords(normalized_query))
        return ProcessedQuery(
            original_query=query,
            normalized_query=normalized_query,
            keywords=keywords,
        )
