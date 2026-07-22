import uuid
from typing import Literal

from pydantic import BaseModel, Field


class TMSearchRequest(BaseModel):
    text: str
    language: str
    top_k: int = Field(default=5, ge=1, le=20)


class TMMatch(BaseModel):
    pair_id: uuid.UUID
    source_text: str
    target_text: str
    vector_score: float
    bm25_score: float
    rerank_score: float


class TMSearchResponse(BaseModel):
    matches: list[TMMatch]
    decision: Literal["match", "no_match"]


class TMPairCreateRequest(BaseModel):
    source_text: str
    target_text: str
    language: str
    domain: str = "lease_deed"
    created_from_translation_id: uuid.UUID | None = None


class TMPairCreateResponse(BaseModel):
    pair_id: uuid.UUID
