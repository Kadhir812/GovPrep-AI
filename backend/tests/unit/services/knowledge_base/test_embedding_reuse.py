from domain.entities.chunk import Chunk
from domain.entities.stored_embedding import StoredEmbedding
from services.knowledge_base.embedding_reuse import embed_text_fingerprint, plan_embedding_reuse


def _chunk(index: int, embed_text: str) -> Chunk:
    return Chunk(
        index=index, text=embed_text, embed_text=embed_text, unit=None, section=None, heading=None,
        heading_path=(), content_type="concept", page_start=1, page_end=1, token_count=1,
    )


def _stored(embed_text: str, vector: list[float], model: str = "text-embedding-3-large") -> StoredEmbedding:
    return StoredEmbedding(
        vector_id="v", embed_text_hash=embed_text_fingerprint(embed_text), embedding=vector, embedding_model=model
    )


def test_matching_fingerprint_is_reused_and_miss_is_embedded():
    chunks = [_chunk(0, "unchanged text"), _chunk(1, "brand new text")]
    stored = [_stored("unchanged text", [0.5, 0.6])]

    plan = plan_embedding_reuse(chunks, stored)

    assert plan.positions_to_embed == [1]
    assert plan.reused[0].vector == [0.5, 0.6]
    assert plan.reused[0].model == "text-embedding-3-large"
    assert plan.reused[0].chunk_index == 0


def test_changed_embed_text_is_never_reused():
    """Any parser/chunker/header change that alters the embedding input
    changes the fingerprint - the chunk must be re-embedded."""
    plan = plan_embedding_reuse([_chunk(0, "text v2")], [_stored("text v1", [0.5])])

    assert plan.positions_to_embed == [0]
    assert plan.reused == {}


def test_legacy_records_without_fingerprint_never_match():
    legacy = StoredEmbedding(vector_id="old", embed_text_hash="", embedding=[0.5], embedding_model="")

    plan = plan_embedding_reuse([_chunk(0, "some text")], [legacy])

    assert plan.positions_to_embed == [0]


def test_duplicate_fingerprints_are_consumed_one_for_one():
    """Two identical chunks against ONE stored copy: one reuses, one embeds -
    a stored vector is never handed out twice."""
    chunks = [_chunk(0, "same text"), _chunk(1, "same text")]
    stored = [_stored("same text", [0.5])]

    plan = plan_embedding_reuse(chunks, stored)

    assert len(plan.reused) == 1
    assert len(plan.positions_to_embed) == 1


def test_empty_store_embeds_everything():
    plan = plan_embedding_reuse([_chunk(0, "a"), _chunk(1, "b")], [])

    assert plan.positions_to_embed == [0, 1]
    assert plan.reused == {}
