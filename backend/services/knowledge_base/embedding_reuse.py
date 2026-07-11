"""Diff detection for re-indexing: reuse stored embeddings for chunks whose
embedding input is byte-identical to a previously stored one.

The diff key is a SHA-256 fingerprint of `chunk.embed_text` - the *exact*
string the embedding services send to the model (see
openai_embedding_service.py). That makes reuse trivially safe and precise:

- A parser/chunker/contextual-header change that alters the embedding input
  changes the fingerprint -> the chunk is re-embedded (correct).
- A change that doesn't feed the embedding input - subject metadata, new
  table chunks alongside unchanged text chunks, Chroma metadata shape -
  leaves the fingerprint identical -> the stored vector is reused and no
  OpenAI call is made for that chunk.

Fingerprints are stamped into each vector's Chroma metadata at write time
(`embed_text_hash`, plus `embedding_model` so a reused vector keeps honest
provenance). Vectors written before fingerprinting existed have no hash and
are simply never reused - the first re-index of an old book pays full price
and writes the fingerprints; every re-index after that only embeds what
actually changed."""

import hashlib
from dataclasses import dataclass, field

from domain.entities.chunk import Chunk
from domain.entities.embedding import Embedding
from domain.entities.stored_embedding import StoredEmbedding


def embed_text_fingerprint(embed_text: str) -> str:
    return hashlib.sha256(embed_text.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class EmbeddingReusePlan:
    """Positional plan over one run's chunk list: `reused[i]` is a ready
    Embedding for chunks[i] recovered from the store; `positions_to_embed`
    are the chunk positions that genuinely need a new embedding call."""

    reused: dict[int, Embedding] = field(default_factory=dict)
    positions_to_embed: list[int] = field(default_factory=list)


def plan_embedding_reuse(chunks: list[Chunk], stored: list[StoredEmbedding]) -> EmbeddingReusePlan:
    """Match each chunk's embed-text fingerprint against the stored vectors.
    Duplicate fingerprints are consumed one-for-one (two identical chunks
    reuse at most two identical stored vectors), and stored records without
    a fingerprint (pre-fingerprinting writes) never match anything."""
    available: dict[str, list[StoredEmbedding]] = {}
    for record in stored:
        if record.embed_text_hash:
            available.setdefault(record.embed_text_hash, []).append(record)

    reused: dict[int, Embedding] = {}
    positions_to_embed: list[int] = []
    for position, chunk in enumerate(chunks):
        candidates = available.get(embed_text_fingerprint(chunk.embed_text))
        if candidates:
            record = candidates.pop()
            reused[position] = Embedding(
                chunk_index=chunk.index, vector=list(record.embedding), model=record.embedding_model
            )
        else:
            positions_to_embed.append(position)
    return EmbeddingReusePlan(reused=reused, positions_to_embed=positions_to_embed)
