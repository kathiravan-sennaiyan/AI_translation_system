"""Hybrid translation-memory retrieval: vector search (Qdrant) + BM25
(Postgres full-text) combined and reranked, producing a match/no-match
decision the Translation Orchestrator acts on.
"""

import uuid
from dataclasses import dataclass
from functools import lru_cache

from sentence_transformers import CrossEncoder
from sqlalchemy import text as sql_text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.integrations import qdrant_client
from app.integrations.embeddings import embed_text

logger = get_logger(__name__)


@dataclass
class TMMatchResult:
    pair_id: uuid.UUID
    source_text: str
    target_text: str
    vector_score: float
    bm25_score: float
    rerank_score: float


@lru_cache
def _reranker() -> CrossEncoder:
    return CrossEncoder(settings.reranker_model_name)


async def _bm25_search(
    db: AsyncSession, query: str, language: str, top_k: int
) -> list[dict]:
    """Postgres full-text search as a BM25-style keyword signal, catching
    exact-token overlap (parcel numbers, section refs) vector search can miss."""
    result = await db.execute(
        sql_text(
            """
            SELECT id, source_text, target_text,
                   ts_rank_cd(source_tsv, plainto_tsquery('simple', :query)) AS score
            FROM translation_memory_pairs
            WHERE language = :language
              AND approved = true
              AND source_tsv @@ plainto_tsquery('simple', :query)
            ORDER BY score DESC
            LIMIT :top_k
            """
        ),
        {"query": query, "language": language, "top_k": top_k},
    )
    return [dict(row._mapping) for row in result]


async def hybrid_search(
    db: AsyncSession, text: str, language: str, top_k: int = 5
) -> tuple[list[TMMatchResult], str]:
    vector = embed_text(text)

    vector_hits = qdrant_client.search_tm(language, vector, top_k=top_k)
    bm25_hits = await _bm25_search(db, text, language, top_k=top_k)

    bm25_by_id = {str(h["id"]): h for h in bm25_hits}
    max_bm25 = max((h["score"] for h in bm25_hits), default=1.0) or 1.0

    candidates: dict[str, TMMatchResult] = {}
    for hit in vector_hits:
        pair_id = hit.payload["pg_pair_id"]
        bm25_hit = bm25_by_id.get(pair_id)
        candidates[pair_id] = TMMatchResult(
            pair_id=uuid.UUID(pair_id),
            source_text=hit.payload["source_text"],
            target_text="",  # filled in below once we fetch target text
            vector_score=hit.score,
            bm25_score=(bm25_hit["score"] / max_bm25) if bm25_hit else 0.0,
            rerank_score=0.0,
        )

    # Include BM25-only hits that vector search missed
    for pair_id, hit in bm25_by_id.items():
        if pair_id not in candidates:
            candidates[pair_id] = TMMatchResult(
                pair_id=uuid.UUID(pair_id),
                source_text=hit["source_text"],
                target_text=hit["target_text"],
                vector_score=0.0,
                bm25_score=hit["score"] / max_bm25,
                rerank_score=0.0,
            )
        else:
            candidates[pair_id].target_text = hit["target_text"]

    if not candidates:
        return [], "no_match"

    # Vector-only hits won't have target_text yet (BM25 query returns it, vector search doesn't) -
    # backfill those from Postgres in a single batch lookup.
    missing_ids = [pid for pid, c in candidates.items() if not c.target_text]
    if missing_ids:
        result = await db.execute(
            sql_text(
                "SELECT id, target_text FROM translation_memory_pairs WHERE id = ANY(:ids)"
            ),
            {"ids": missing_ids},
        )
        target_by_id = {str(row.id): row.target_text for row in result}
        for pid in missing_ids:
            candidates[pid].target_text = target_by_id.get(pid, "")

    # Rerank the combined candidate pool for precision
    pairs = [(text, c.source_text) for c in candidates.values()]
    rerank_scores = _reranker().predict(pairs)
    for candidate, score in zip(candidates.values(), rerank_scores, strict=True):
        candidate.rerank_score = float(score)

    ranked = sorted(candidates.values(), key=lambda c: c.rerank_score, reverse=True)
    top = ranked[0]

    decision = "match" if top.rerank_score >= settings.tm_match_threshold else "no_match"
    logger.info(
        "tm_search_complete",
        decision=decision,
        top_score=top.rerank_score,
        candidates=len(ranked),
    )
    return ranked[:top_k], decision
