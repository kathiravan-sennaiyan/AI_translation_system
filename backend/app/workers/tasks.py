"""Celery tasks. Each task wraps an async service call with `asyncio.run`,
since the service layer is async (SQLAlchemy async engine) but Celery
workers execute tasks synchronously.
"""

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.models.document import Document, DocumentStatus
from app.models.job import Job, JobStatus
from app.models.segment import Segment
from app.services import document_service, render_service, translation_service
from app.services.entity_detection import Placeholder
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


def _run(coro):
    return asyncio.run(coro)


@celery_app.task(name="run_document_pipeline")
def run_document_pipeline(document_id: str) -> None:
    _run(_run_document_pipeline_async(document_id))


async def _run_document_pipeline_async(document_id: str) -> None:
    async with AsyncSessionLocal() as db:
        document = await db.get(Document, uuid.UUID(document_id))
        if document is None:
            logger.error("pipeline_document_not_found", document_id=document_id)
            return

        segment_count = await document_service.parse_and_store_segments(db, document)
        logger.info("document_parsed", document_id=document_id, segments=segment_count)

        document.status = DocumentStatus.TRANSLATING
        await db.commit()

    # Kick off translation once parsing/segmentation is committed
    await _translate_all_segments_async(document_id, job_id=None)


@celery_app.task(name="translate_all_segments")
def translate_all_segments(document_id: str, job_id: str) -> None:
    _run(_translate_all_segments_async(document_id, job_id))


async def _translate_all_segments_async(document_id: str, job_id: str | None) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, uuid.UUID(job_id)) if job_id else None
        if job:
            job.status = JobStatus.RUNNING
            job.started_at = datetime.now(timezone.utc)
            await db.commit()

        result = await db.execute(
            select(Segment).where(Segment.document_id == uuid.UUID(document_id))
        )
        segments = list(result.scalars().all())

        document = await db.get(Document, uuid.UUID(document_id))

        for segment in segments:
            placeholders = [
                Placeholder(type=p["type"], span=tuple(p["span"]), value=p["value"])
                for p in segment.placeholders
            ]
            try:
                await translation_service.translate_segment(
                    db, segment.id, segment.source_text, document.target_language, placeholders
                )
            except Exception:
                logger.exception("segment_translation_failed", segment_id=str(segment.id))

        document.status = DocumentStatus.IN_REVIEW
        await db.commit()

        if job:
            job.status = JobStatus.DONE
            job.finished_at = datetime.now(timezone.utc)
            await db.commit()

    logger.info("document_translation_complete", document_id=document_id)


@celery_app.task(name="render_document_task")
def render_document_task(document_id: str, job_id: str) -> None:
    _run(_render_document_async(document_id, job_id))


async def _render_document_async(document_id: str, job_id: str) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(Job, uuid.UUID(job_id))
        if job:
            job.status = JobStatus.RUNNING
            job.started_at = datetime.now(timezone.utc)
            await db.commit()

        document = await db.get(Document, uuid.UUID(document_id))
        if document is None:
            logger.error("render_document_not_found", document_id=document_id)
            return

        document.status = DocumentStatus.RENDERING
        await db.commit()

        try:
            await render_service.render_document(db, document.id, document.target_language)
            document.status = DocumentStatus.COMPLETED
            if job:
                job.status = JobStatus.DONE
                job.finished_at = datetime.now(timezone.utc)
        except Exception:
            logger.exception("render_failed", document_id=document_id)
            document.status = DocumentStatus.FAILED
            if job:
                job.status = JobStatus.ERROR
                job.error_log = "Rendering failed; see worker logs"
                job.finished_at = datetime.now(timezone.utc)

        await db.commit()
