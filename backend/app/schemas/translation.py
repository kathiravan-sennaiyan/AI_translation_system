import uuid
from typing import Literal

from pydantic import BaseModel


class TranslateSegmentRequest(BaseModel):
    segment_id: uuid.UUID
    source_text: str
    target_language: str
    mode: Literal["standard", "reword_synonym", "reword_restructure"] = "standard"


class TranslateSegmentResponse(BaseModel):
    translation_id: uuid.UUID
    target_text: str
    source: str
    confidence: float | None = None
    requires_review: bool
    alternatives: list[str] | None = None


class TranslateDocumentResponse(BaseModel):
    job_id: uuid.UUID


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    stage: str
    status: str
    progress: float | None = None
