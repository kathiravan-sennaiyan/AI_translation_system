from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.integrations import qdrant_client
from app.integrations.embeddings import embed_text
from app.models.translation_memory import TranslationMemoryPair
from app.schemas.tm import (
    TMMatch,
    TMPairCreateRequest,
    TMPairCreateResponse,
    TMSearchRequest,
    TMSearchResponse,
)
from app.services import retrieval_service

router = APIRouter(prefix="/tm", tags=["translation-memory"])


@router.post("/search", response_model=TMSearchResponse)
async def search_tm(
    payload: TMSearchRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> TMSearchResponse:
    matches, decision = await retrieval_service.hybrid_search(
        db, payload.text, payload.language, payload.top_k
    )
    return TMSearchResponse(
        matches=[
            TMMatch(
                pair_id=m.pair_id,
                source_text=m.source_text,
                target_text=m.target_text,
                vector_score=m.vector_score,
                bm25_score=m.bm25_score,
                rerank_score=m.rerank_score,
            )
            for m in matches
        ],
        decision=decision,
    )


@router.post("/pairs", response_model=TMPairCreateResponse, status_code=201)
async def create_pair(
    payload: TMPairCreateRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> TMPairCreateResponse:
    import uuid

    pair_id = uuid.uuid4()
    vector = embed_text(payload.source_text)
    qdrant_client.upsert_tm_pair(
        language=payload.language,
        pair_id=pair_id,
        vector=vector,
        source_text=payload.source_text,
        domain=payload.domain,
        approved=True,
    )
    pair = TranslationMemoryPair(
        id=pair_id,
        source_text=payload.source_text,
        target_text=payload.target_text,
        language=payload.language,
        domain=payload.domain,
        qdrant_point_id=pair_id,
        created_from=payload.created_from_translation_id,
    )
    db.add(pair)
    await db.commit()
    return TMPairCreateResponse(pair_id=pair.id)
