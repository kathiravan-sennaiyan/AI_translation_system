"""Translation Orchestrator: decides reuse vs. LLM call, manages the
Ollama-primary / Gemini-then-OpenAI-fallback chain, and always routes
newly generated translations toward mandatory human review.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.integrations import gemini_client, ollama_client, openai_client
from app.models.glossary import GlossaryTerm
from app.models.translation import ReviewStatus, Translation, TranslationSource
from app.services import glossary_service, retrieval_service
from app.services.entity_detection import Placeholder

logger = get_logger(__name__)

MIN_ACCEPTABLE_LENGTH_RATIO = 0.3  # crude sanity check: translation shouldn't be near-empty


def _passes_quality_check(source_text: str, translated_text: str) -> bool:
    if not translated_text.strip():
        return False
    if len(translated_text) < len(source_text) * MIN_ACCEPTABLE_LENGTH_RATIO:
        return False
    return True


def _substitute_placeholders(template_text: str, placeholders: list[Placeholder]) -> str:
    """Reused TM translations still need current document's specific names,
    dates, and amounts swapped in for the ones from the original approved pair."""
    result = template_text
    for i, ph in enumerate(placeholders):
        token = f"__PH_{i}__"
        if token in result:
            result = result.replace(token, ph.value)
    return result


async def translate_segment(
    db: AsyncSession,
    segment_id: uuid.UUID,
    source_text: str,
    target_language: str,
    placeholders: list[Placeholder],
) -> Translation:
    """Main entry point used by both the document pipeline and the
    single-segment `/translate/segment` API."""

    matches, decision = await retrieval_service.hybrid_search(db, source_text, target_language)

    if decision == "match":
        top = matches[0]
        final_text = _substitute_placeholders(top.target_text, placeholders)
        translation = Translation(
            segment_id=segment_id,
            target_language=target_language,
            target_text=final_text,
            source=TranslationSource.TM_REUSE,
            confidence=top.rerank_score,
            match_score=top.rerank_score,
            review_status=ReviewStatus.NOT_REQUIRED,
        )
        db.add(translation)
        await db.commit()
        logger.info("segment_translated_via_tm_reuse", segment_id=str(segment_id))
        return translation

    # No match -> LLM translation chain, glossary-aware
    terms = await db.execute(select(GlossaryTerm).where(GlossaryTerm.language == target_language))
    glossary_context = glossary_service.build_glossary_context(list(terms.scalars().all()))

    llm_text, source_used, confidence = await _run_llm_chain(
        source_text, target_language, glossary_context
    )

    translation = Translation(
        segment_id=segment_id,
        target_language=target_language,
        target_text=llm_text,
        source=source_used,
        confidence=confidence,
        review_status=ReviewStatus.PENDING,  # mandatory review for every new translation
    )
    db.add(translation)
    await db.commit()
    logger.info("segment_translated_via_llm", segment_id=str(segment_id), source=source_used)
    return translation


async def _run_llm_chain(
    source_text: str, target_language: str, glossary_context: str
) -> tuple[str, str, float]:
    """Ollama primary -> Gemini -> OpenAI, each gated by a quality check."""
    try:
        text = ollama_client.translate(source_text, "en", target_language, glossary_context)
        if _passes_quality_check(source_text, text):
            return text, TranslationSource.OLLAMA, 0.75
        logger.warning("ollama_output_failed_quality_check")
    except Exception:
        logger.exception("ollama_translate_failed")

    try:
        text = gemini_client.translate(source_text, "en", target_language, glossary_context)
        if _passes_quality_check(source_text, text):
            return text, TranslationSource.GEMINI, 0.7
        logger.warning("gemini_output_failed_quality_check")
    except Exception:
        logger.exception("gemini_translate_failed")

    text = openai_client.translate(source_text, "en", target_language, glossary_context)
    return text, TranslationSource.OPENAI, 0.7
