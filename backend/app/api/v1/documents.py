import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.document import Document
from app.models.segment import Segment
from app.models.translation import Translation
from app.schemas.document import DocumentCreateResponse, DocumentProgress, DocumentStatusResponse
from app.schemas.segment import SegmentListResponse, SegmentOut
from app.services import document_service
from sqlalchemy import select

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=DocumentCreateResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile,
    target_language: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> DocumentCreateResponse:
    try:
        document = await document_service.save_upload(
            db, file, target_language, uuid.UUID(user.user_id)
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    # Parsing + translation are dispatched as background jobs; see app.workers.tasks
    from app.workers.tasks import run_document_pipeline

    run_document_pipeline.delay(str(document.id))

    return DocumentCreateResponse(
        document_id=document.id, status=document.status, target_language=document.target_language
    )


@router.get("/{document_id}", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> DocumentStatusResponse:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    progress = await document_service.get_progress(db, document_id)

    return DocumentStatusResponse(
        document_id=document.id,
        status=document.status,
        target_language=document.target_language,
        progress=DocumentProgress(**progress),
        created_at=document.created_at,
    )


@router.get("/{document_id}/segments", response_model=SegmentListResponse)
async def list_segments(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> SegmentListResponse:
    stmt = (
        select(Segment, Translation)
        .outerjoin(Translation, Translation.segment_id == Segment.id)
        .where(Segment.document_id == document_id)
        .order_by(Segment.segment_index)
    )
    result = await db.execute(stmt)

    segments = [
        SegmentOut(
            segment_id=segment.id,
            segment_index=segment.segment_index,
            segment_type=segment.segment_type,
            source_text=segment.source_text,
            translation_status=translation.review_status if translation else None,
        )
        for segment, translation in result.all()
    ]
    return SegmentListResponse(segments=segments)


@router.get("/{document_id}/download")
async def download_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> FileResponse:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if document.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Document is not ready for download"
        )

    import os

    pdf_path = os.path.join(
        os.path.dirname(document.storage_path), f"translated_{document.target_language}.pdf"
    )
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF not found")

    return FileResponse(pdf_path, media_type="application/pdf", filename=os.path.basename(pdf_path))
