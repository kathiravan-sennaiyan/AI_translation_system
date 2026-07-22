import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentCreateResponse(BaseModel):
    document_id: uuid.UUID
    status: str
    target_language: str


class DocumentProgress(BaseModel):
    total_segments: int
    translated: int
    reviewed: int


class DocumentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    status: str
    target_language: str
    progress: DocumentProgress | None = None
    created_at: datetime
