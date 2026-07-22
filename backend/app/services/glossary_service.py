import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import qdrant_client
from app.integrations.embeddings import embed_text
from app.models.glossary import GlossaryTerm
from app.schemas.glossary import GlossaryTermCreate, GlossaryTermUpdate


async def list_terms(db: AsyncSession, language: str, domain: str | None = None) -> list[GlossaryTerm]:
    stmt = select(GlossaryTerm).where(GlossaryTerm.language == language)
    if domain:
        stmt = stmt.where(GlossaryTerm.domain == domain)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def create_term(db: AsyncSession, payload: GlossaryTermCreate) -> GlossaryTerm:
    term = GlossaryTerm(**payload.model_dump())
    db.add(term)
    await db.flush()

    vector = embed_text(payload.term_source)
    qdrant_client.ensure_collection(qdrant_client.glossary_collection_name(payload.language))
    qdrant_client.get_client().upsert(
        collection_name=qdrant_client.glossary_collection_name(payload.language),
        points=[
            {
                "id": str(term.id),
                "vector": vector,
                "payload": {
                    "pg_glossary_id": str(term.id),
                    "term_source": payload.term_source,
                    "term_target": payload.term_target,
                    "domain": payload.domain,
                },
            }
        ],
    )
    await db.commit()
    return term


async def update_term(db: AsyncSession, term_id: uuid.UUID, payload: GlossaryTermUpdate) -> GlossaryTerm | None:
    term = await db.get(GlossaryTerm, term_id)
    if not term:
        return None
    term.term_target = payload.term_target
    term.notes = payload.notes
    await db.commit()
    return term


async def delete_term(db: AsyncSession, term_id: uuid.UUID) -> bool:
    term = await db.get(GlossaryTerm, term_id)
    if not term:
        return False
    await db.delete(term)
    await db.commit()
    return True


def build_glossary_context(terms: list[GlossaryTerm]) -> str:
    """Render glossary terms as a few-shot style prompt block for the LLM."""
    if not terms:
        return ""
    lines = [f'"{t.term_source}" must be translated as "{t.term_target}"' for t in terms]
    return "Use these fixed legal-term translations:\n" + "\n".join(lines)


def flag_terms_in_text(text: str, terms: list[GlossaryTerm]) -> list[str]:
    return [t.term_source for t in terms if t.term_source.lower() in text.lower()]
