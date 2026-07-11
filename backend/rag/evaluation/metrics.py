import math

# Pure, dependency-free IR metrics - no retrieval or I/O of any kind here,
# same "no rag/ module touches a database or the network" convention as
# every other rag/ package. Each function only ever sees plain ids/ints/
# floats, so they're testable with hand-computed expected values.


def recall_at_k(retrieved_ids: tuple[str, ...], relevant_ids: set[str], k: int) -> float:
    """Fraction of the ground-truth relevant ids found within the first k
    retrieved ids. 0.0 when there's nothing to find (empty relevant_ids) or
    nothing was asked for (k <= 0), rather than raising - a benchmark
    question with no labeled ground truth contributes no signal, not an
    error."""
    if not relevant_ids or k <= 0:
        return 0.0
    hits = sum(1 for chunk_id in retrieved_ids[:k] if chunk_id in relevant_ids)
    return hits / len(relevant_ids)


def reciprocal_rank(retrieved_ids: tuple[str, ...], relevant_ids: set[str]) -> float:
    """1 / (rank of the first relevant id found), or 0.0 if none of the
    retrieved ids are relevant (or there's no ground truth at all)."""
    if not relevant_ids:
        return 0.0
    for rank, chunk_id in enumerate(retrieved_ids, start=1):
        if chunk_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def dcg_at_k(retrieved_ids: tuple[str, ...], relevance_by_id: dict[str, int], k: int) -> float:
    """Discounted Cumulative Gain over the first k retrieved ids, using
    graded relevance (defaulting to 0 for any id relevance_by_id doesn't
    mention). Non-positive grades contribute nothing, same as "not
    relevant"."""
    if k <= 0:
        return 0.0
    total = 0.0
    for rank, chunk_id in enumerate(retrieved_ids[:k], start=1):
        relevance = relevance_by_id.get(chunk_id, 0)
        if relevance <= 0:
            continue
        total += relevance / math.log2(rank + 1)
    return total


def ndcg_at_k(retrieved_ids: tuple[str, ...], relevance_by_id: dict[str, int], k: int) -> float:
    """DCG@k normalized by the DCG of the ideal ordering (every relevant id,
    highest grade first, up to k of them) - so a perfect ranking scores 1.0
    regardless of how many relevant ids exist. 0.0 when there's no positive
    relevance anywhere (nothing an ideal ranking could have gotten right
    either), avoiding a division by zero."""
    ideal_relevances = sorted((grade for grade in relevance_by_id.values() if grade > 0), reverse=True)[:k]
    ideal_dcg = sum(grade / math.log2(rank + 1) for rank, grade in enumerate(ideal_relevances, start=1))
    if ideal_dcg <= 0.0:
        return 0.0
    return dcg_at_k(retrieved_ids, relevance_by_id, k) / ideal_dcg
