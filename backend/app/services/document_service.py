import os
import uuid

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import Document, DocumentStatus
from app.models.segment import Segment
from app.models.translation import ReviewStatus, Translation
from app.services.docx_parser import parse_docx
from app.services.entity_detection import detect_placeholders


async def save_upload(
    db: AsyncSession, file: UploadFile, target_language: str, created_by: uuid.UUID
) -> Document:
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise ValueError("Only .docx files are accepted")

    document_id = uuid.uuid4()
    doc_dir = os.path.join(settings.storage_dir, str(document_id))
    os.makedirs(doc_dir, exist_ok=True)
    storage_path = os.path.join(doc_dir, file.filename)

    with open(storage_path, "wb") as f:
        f.write(await file.read())

    document = Document(
        id=document_id,
        file_name=file.filename,
        storage_path=storage_path,
        target_language=target_language,
        status=DocumentStatus.UPLOADED,
        created_by=created_by,
    )
    db.add(document)
    await db.commit()
    return document


async def parse_and_store_segments(db: AsyncSession, document: Document) -> int:
    document.status = DocumentStatus.PARSING
    await db.commit()

    parsed = parse_docx(document.storage_path)

    for p in parsed:
        placeholders = detect_placeholders(p.source_text)
        segment = Segment(
            document_id=document.id,
            segment_index=p.segment_index,
            segment_type=p.segment_type,
            source_text=p.source_text,
            placeholders=[
                {"type": ph.type, "span": list(ph.span), "value": ph.value} for ph in placeholders
            ],
            position_meta=p.position_meta,
        )
        db.add(segment)

    await db.commit()
    return len(parsed)


async def get_progress(db: AsyncSession, document_id: uuid.UUID) -> dict:
    total = await db.scalar(
        select(func.count()).select_from(Segment).where(Segment.document_id == document_id)
    )
    translated = await db.scalar(
        select(func.count())
        .select_from(Translation)
        .join(Segment, Translation.segment_id == Segment.id)
        .where(Segment.document_id == document_id)
    )
    reviewed = await db.scalar(
        select(func.count())
        .select_from(Translation)
        .join(Segment, Translation.segment_id == Segment.id)
        .where(
            Segment.document_id == document_id,
            Translation.review_status.in_(
                [ReviewStatus.APPROVED, ReviewStatus.EDITED, ReviewStatus.NOT_REQUIRED]
            ),
        )
    )
    return {
        "total_segments": total or 0,
        "translated": translated or 0,
        "reviewed": reviewed or 0,
    }
