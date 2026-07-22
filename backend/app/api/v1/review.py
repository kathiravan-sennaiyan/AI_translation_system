import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user, require_role
from app.schemas.review import (
    ApproveRequest,
    EditApproveRequest,
    RejectRequest,
    ReviewActionResponse,
    ReviewQueueResponse,
    RewordRequest,
    RewordResponse,
    SelectAlternativeRequest,
    SelectAlternativeResponse,
)
from app.services import review_service

router = APIRouter(tags=["review"])


@router.get("/review/queue", response_model=ReviewQueueResponse)
async def get_review_queue(
    document_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> ReviewQueueResponse:
    items = await review_service.get_queue(db, document_id)
    return ReviewQueueResponse(items=items)


@router.post("/review/{translation_id}/approve", response_model=ReviewActionResponse)
async def approve_translation(
    translation_id: uuid.UUID,
    payload: ApproveRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("reviewer", "admin")),
) -> ReviewActionResponse:
    try:
        result = await review_service.approve(db, translation_id, payload.reviewer_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ReviewActionResponse(**result)


@router.post("/review/{translation_id}/edit", response_model=ReviewActionResponse)
async def edit_translation(
    translation_id: uuid.UUID,
    payload: EditApproveRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("reviewer", "admin")),
) -> ReviewActionResponse:
    try:
        result = await review_service.edit_and_approve(
            db, translation_id, payload.reviewer_id, payload.edited_text, payload.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ReviewActionResponse(**result)


@router.post("/review/{translation_id}/reject", response_model=ReviewActionResponse)
async def reject_translation(
    translation_id: uuid.UUID,
    payload: RejectRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("reviewer", "admin")),
) -> ReviewActionResponse:
    try:
        result = await review_service.reject(db, translation_id, payload.reviewer_id, payload.reason)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ReviewActionResponse(**result)


@router.post("/segments/{segment_id}/reword", response_model=RewordResponse)
async def reword_segment(
    segment_id: uuid.UUID,
    payload: RewordRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> RewordResponse:
    try:
        result = await review_service.reword(
            db, segment_id, payload.mode, payload.target_word, payload.context_segment_ids
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return RewordResponse(**result)


@router.post("/segments/{segment_id}/select-alternative", response_model=SelectAlternativeResponse)
async def select_alternative(
    segment_id: uuid.UUID,
    payload: SelectAlternativeRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> SelectAlternativeResponse:
    from app.models.translation import Translation
    from sqlalchemy import select as sa_select

    result = await db.execute(sa_select(Translation).where(Translation.segment_id == segment_id))
    translation = result.scalars().first()
    if translation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Translation not found")

    edit_result = await review_service.edit_and_approve(
        db, translation.id, payload.reviewer_id, payload.chosen_text, "user-selected reword"
    )
    return SelectAlternativeResponse(status=edit_result["status"], translation_id=translation.id)
