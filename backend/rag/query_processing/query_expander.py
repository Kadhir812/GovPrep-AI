from domain.entities.processed_query import ProcessedQuery
from domain.interfaces.query_expander import IQueryExpander
from rag.query_processing.expansion_rules import DEFAULT_EXPANSION_RULES


class QueryExpander(IQueryExpander):
    """Deterministic, rule-based query expansion - no LLM. Looks up each of
    the query's already-extracted keywords in a swappable term table and
    returns the related terms found, deduped against each other and against
    terms already literally present in the query. Never touches the
    ProcessedQuery it's given - expand() is read-only."""

    def __init__(self, expansion_rules: dict[str, tuple[str, ...]] | None = None) -> None:
        self._expansion_rules = expansion_rules if expansion_rules is not None else DEFAULT_EXPANSION_RULES

    def expand(self, processed_query: ProcessedQuery) -> tuple[str, ...]:
        existing_keywords = set(processed_query.keywords)
        expansion_terms: list[str] = []
        seen_terms: set[str] = set()

        for keyword in processed_query.keywords:
            for term in self._expansion_rules.get(keyword.lower(), ()):
                normalized_term = term.lower()
                if normalized_term in seen_terms or normalized_term in existing_keywords:
                    continue
                seen_terms.add(normalized_term)
                expansion_terms.append(term)

        return tuple(expansion_terms)
