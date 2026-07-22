import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models.document import Document
from app.models.job import Job
from app.schemas.translation import TranslateDocumentResponse

router = APIRouter(tags=["render"])


@router.post(
    "/documents/{document_id}/render",
    response_model=TranslateDocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def render_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> TranslateDocumentResponse:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    from app.workers.tasks import render_document_task

    job = Job(document_id=document_id, stage="rendering")
    db.add(job)
    await db.commit()

    render_document_task.delay(str(document_id), str(job.id))
    return TranslateDocumentResponse(job_id=job.id)


@router.get("/documents/{document_id}/render-status")
async def render_status(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> dict:
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    return {
        "status": document.status,
        "pdf_url": (
            f"/api/v1/documents/{document_id}/download" if document.status == "completed" else None
        ),
    }
