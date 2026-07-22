import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.document import Document
from app.models.job import Job
from app.schemas.translation import (
    JobStatusResponse,
    TranslateDocumentResponse,
    TranslateSegmentRequest,
    TranslateSegmentResponse,
)
from app.services import translation_service
from app.services.entity_detection import detect_placeholders

router = APIRouter(tags=["translation"])


@router.post("/translate/segment", response_model=TranslateSegmentResponse)
async def translate_segment(
    payload: TranslateSegmentRequest,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> TranslateSegmentResponse:
    if payload.mode != "standard":
        # Reword flows are handled by the dedicated review/reword endpoint;
        # this branch keeps the contract documented in one place.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use POST /segments/{segment_id}/reword for reword_synonym / reword_restructure",
        )

    placeholders = detect_placeholders(payload.source_text)
    translation = await translation_service.translate_segment(
        db, payload.segment_id, payload.source_text, payload.target_language, placeholders
    )

    return TranslateSegmentResponse(
        translation_id=translation.id,
        target_text=translation.target_text,
        source=translation.source,
        confidence=float(translation.confidence) if translation.confidence is not None else None,
        requires_review=translation.review_status == "pending",
    )


@router.post(
    "/documents/{document_id}/translate",
    response_model=TranslateDocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def translate_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> TranslateDocumentResponse:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    from app.workers.tasks import translate_all_segments

    job = Job(document_id=document_id, stage="translating")
    db.add(job)
    await db.commit()

    translate_all_segments.delay(str(document_id), str(job.id))
    return TranslateDocumentResponse(job_id=job.id)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> JobStatusResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    progress = None
    if job.status == "running":
        from app.services.document_service import get_progress

        stats = await get_progress(db, job.document_id)
        progress = (stats["translated"] / stats["total_segments"]) if stats["total_segments"] else 0.0

    return JobStatusResponse(job_id=job.id, stage=job.stage, status=job.status, progress=progress)
