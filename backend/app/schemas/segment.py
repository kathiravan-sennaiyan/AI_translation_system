import uuid

from pydantic import BaseModel


class SegmentOut(BaseModel):
    segment_id: uuid.UUID
    segment_index: int
    segment_type: str
    source_text: str
    translation_status: str | None = None


class SegmentListResponse(BaseModel):
    segments: list[SegmentOut]
