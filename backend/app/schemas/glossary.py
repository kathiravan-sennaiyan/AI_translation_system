import uuid

from pydantic import BaseModel


class GlossaryTermCreate(BaseModel):
    term_source: str
    term_target: str
    language: str
    domain: str = "legal"
    notes: str | None = None


class GlossaryTermUpdate(BaseModel):
    term_target: str
    notes: str | None = None


class GlossaryTermOut(BaseModel):
    id: uuid.UUID
    term_source: str
    term_target: str
    language: str
    domain: str
    notes: str | None = None

    class Config:
        from_attributes = True
