from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models import AccountSessionEntity, UserProfileEntity


class AccountEntity(Base):
    __tablename__ = "account"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    password: Mapped[str | None] = mapped_column(String)
    child: Mapped[list["UserProfileEntity"]] = relationship(
        "UserProfileEntity",
        back_populates="account",
        cascade="all, delete-orphan",
    )
    sessions: Mapped[list["AccountSessionEntity"]] = relationship(
        "AccountSessionEntity",
        back_populates="account",
        cascade="all, delete-orphan",
    )

    