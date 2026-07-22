import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, DateTime
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.core.database import Base


class SegmentEdit(Base):
    """Audit trail of user-requested rewording (synonym/restructure) or manual edits."""

    __tablename__ = "segment_edits"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    translation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("translations.id", ondelete="CASCADE")
    )
    original_text: Mapped[str] = mapped_column(String, nullable=False)
    edited_text: Mapped[str] = mapped_column(String, nullable=False)
    edit_type: Mapped[str] = mapped_column(String, nullable=False)  # synonym|restructure|manual
    edited_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
