import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user, require_role
from app.schemas.glossary import GlossaryTermCreate, GlossaryTermOut, GlossaryTermUpdate
from app.services import glossary_service

router = APIRouter(prefix="/glossary", tags=["glossary"])


@router.get("", response_model=list[GlossaryTermOut])
async def list_glossary(
    language: str,
    domain: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
) -> list[GlossaryTermOut]:
    terms = await glossary_service.list_terms(db, language, domain)
    return [GlossaryTermOut.model_validate(t) for t in terms]


@router.post("", response_model=GlossaryTermOut, status_code=status.HTTP_201_CREATED)
async def create_glossary_term(
    payload: GlossaryTermCreate,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("admin")),
) -> GlossaryTermOut:
    term = await glossary_service.create_term(db, payload)
    return GlossaryTermOut.model_validate(term)


@router.put("/{term_id}", response_model=GlossaryTermOut)
async def update_glossary_term(
    term_id: uuid.UUID,
    payload: GlossaryTermUpdate,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("admin")),
) -> GlossaryTermOut:
    term = await glossary_service.update_term(db, term_id, payload)
    if term is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
    return GlossaryTermOut.model_validate(term)


@router.delete("/{term_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_glossary_term(
    term_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(require_role("admin")),
) -> None:
    deleted = await glossary_service.delete_term(db, term_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term not found")
