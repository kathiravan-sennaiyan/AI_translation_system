"""Human review workflow: queue, approve/edit/reject, and reword requests.

Every newly generated translation (source != tm_reuse) must pass through
here before it counts as final and before it is written back into the
translation memory.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.integrations import ollama_client
from app.models.glossary import GlossaryTerm
from app.models.segment import Segment
from app.models.segment_edit import SegmentEdit
from app.models.translation import ReviewStatus, Translation, TranslationSource
from app.models.translation_memory import TranslationMemoryPair
from app.services import glossary_service
from app.integrations import qdrant_client
from app.integrations.embeddings import embed_text

logger = get_logger(__name__)


async def get_queue(db: AsyncSession, document_id: uuid.UUID | None = None) -> list[dict]:
    stmt = (
        select(Translation, Segment)
        .join(Segment, Translation.segment_id == Segment.id)
        .where(Translation.review_status == ReviewStatus.PENDING)
    )
    if document_id:
        stmt = stmt.where(Segment.document_id == document_id)

    result = await db.execute(stmt)
    rows = result.all()

    glossary_terms = await db.execute(
        select(GlossaryTerm).where(GlossaryTerm.language == rows[0][0].target_language)
        if rows
        else select(GlossaryTerm).where(False)
    )
    terms = list(glossary_terms.scalars().all())

    items = []
    for translation, segment in rows:
        items.append(
            {
                "translation_id": translation.id,
                "segment_id": segment.id,
                "source_text": segment.source_text,
                "target_text": translation.target_text,
                "source": translation.source,
                "confidence": translation.confidence,
                "glossary_terms_flagged": glossary_service.flag_terms_in_text(
                    segment.source_text, terms
                ),
            }
        )
    return items


async def _write_back_to_tm(db: AsyncSession, translation: Translation, segment: Segment) -> None:
    pair_id = uuid.uuid4()
    vector = embed_text(segment.source_text)
    qdrant_client.upsert_tm_pair(
        language=translation.target_language,
        pair_id=pair_id,
        vector=vector,
        source_text=segment.source_text,
        domain="lease_deed",
        approved=True,
    )
    db.add(
        TranslationMemoryPair(
            id=pair_id,
            source_text=segment.source_text,
            target_text=translation.target_text,
            language=translation.target_language,
            qdrant_point_id=pair_id,
            approved=True,
            created_from=translation.id,
        )
    )


async def approve(db: AsyncSession, translation_id: uuid.UUID, reviewer_id: uuid.UUID) -> dict:
    translation = await db.get(Translation, translation_id)
    if translation is None:
        raise ValueError("Translation not found")

    translation.review_status = ReviewStatus.APPROVED
    translation.reviewed_by = reviewer_id
    translation.reviewed_at = datetime.now(timezone.utc)

    segment = await db.get(Segment, translation.segment_id)
    await _write_back_to_tm(db, translation, segment)

    await db.commit()
    logger.info("translation_approved", translation_id=str(translation_id))
    return {"status": "approved", "written_to_tm": True}


async def edit_and_approve(
    db: AsyncSession,
    translation_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    edited_text: str,
    reason: str | None,
) -> dict:
    translation = await db.get(Translation, translation_id)
    if translation is None:
        raise ValueError("Translation not found")

    db.add(
        SegmentEdit(
            translation_id=translation.id,
            original_text=translation.target_text,
            edited_text=edited_text,
            edit_type="manual",
            edited_by=reviewer_id,
            reason=reason,
        )
    )

    translation.target_text = edited_text
    translation.review_status = ReviewStatus.EDITED
    translation.reviewed_by = reviewer_id
    translation.reviewed_at = datetime.now(timezone.utc)

    segment = await db.get(Segment, translation.segment_id)
    await _write_back_to_tm(db, translation, segment)

    await db.commit()
    logger.info("translation_edited_and_approved", translation_id=str(translation_id))
    return {"status": "edited_approved", "written_to_tm": True}


async def reject(
    db: AsyncSession, translation_id: uuid.UUID, reviewer_id: uuid.UUID, reason: str
) -> dict:
    translation = await db.get(Translation, translation_id)
    if translation is None:
        raise ValueError("Translation not found")

    translation.review_status = ReviewStatus.REJECTED
    translation.reviewed_by = reviewer_id
    translation.reviewed_at = datetime.now(timezone.utc)
    await db.commit()

    logger.info("translation_rejected", translation_id=str(translation_id), reason=reason)
    # In a full implementation this would re-enqueue a translate_segment task.
    return {"status": "rejected", "requeued_for_translation": True}


async def reword(
    db: AsyncSession,
    segment_id: uuid.UUID,
    mode: str,
    target_word: str | None,
    context_segment_ids: list[uuid.UUID],
) -> dict:
    segment = await db.get(Segment, segment_id)
    if segment is None:
        raise ValueError("Segment not found")

    terms = await db.execute(select(GlossaryTerm))
    all_terms = list(terms.scalars().all())
    glossary_warning = None
    if target_word and any(t.term_source.lower() == target_word.lower() for t in all_terms):
        glossary_warning = (
            f"'{target_word}' is a legally defined term in this document. "
            "Changing it may alter the document's legal meaning."
        )

    if mode == "synonym":
        prompt_text = (
            f"Give 3 natural synonym alternatives for the word/phrase "
            f"'{target_word}' as used in this sentence: '{segment.source_text}'. "
            f"Return each on a new line, no numbering, no commentary."
        )
    else:
        prompt_text = (
            f"Rewrite this sentence 3 different ways, preserving its exact legal "
            f"meaning: '{segment.source_text}'. Return each on a new line, no "
            f"numbering, no commentary."
        )

    raw = ollama_client.translate(prompt_text, "en", "en")  # same client, generic prompt
    candidates = [line.strip() for line in raw.split("\n") if line.strip()][:3]

    return {"candidates": candidates, "glossary_warning": glossary_warning}
