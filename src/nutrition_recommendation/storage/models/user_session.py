from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models import AccountEntity


class UserSessionEntity(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (Index("uq_user_sessions_user_id", "user_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("account.id"), nullable=False)
    refresh_token_hash: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    user: Mapped["AccountEntity"] = relationship("AccountEntity", back_populates="sessions")