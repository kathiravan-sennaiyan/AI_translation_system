import uuid
from typing import Literal

from pydantic import BaseModel


class ReviewQueueItem(BaseModel):
    translation_id: uuid.UUID
    segment_id: uuid.UUID
    source_text: str
    target_text: str
    source: str
    confidence: float | None
    glossary_terms_flagged: list[str] = []


class ReviewQueueResponse(BaseModel):
    items: list[ReviewQueueItem]


class ApproveRequest(BaseModel):
    reviewer_id: uuid.UUID


class EditApproveRequest(BaseModel):
    reviewer_id: uuid.UUID
    edited_text: str
    reason: str | None = None


class RejectRequest(BaseModel):
    reviewer_id: uuid.UUID
    reason: str


class ReviewActionResponse(BaseModel):
    status: str
    written_to_tm: bool = False
    requeued_for_translation: bool = False


class RewordRequest(BaseModel):
    mode: Literal["synonym", "restructure"]
    target_word: str | None = None
    context_segment_ids: list[uuid.UUID] = []


class RewordResponse(BaseModel):
    candidates: list[str]
    glossary_warning: str | None = None


class SelectAlternativeRequest(BaseModel):
    chosen_text: str
    reviewer_id: uuid.UUID


class SelectAlternativeResponse(BaseModel):
    status: str
    translation_id: uuid.UUID
