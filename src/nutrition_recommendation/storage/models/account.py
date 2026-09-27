from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import Mapped, relationship

from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models import UserProfileEntity


class AccountEntity(Base):
    __tablename__ = "account"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password = Column(String)
    child: Mapped[list["UserProfileEntity"]] = relationship(
        "UserProfileEntity",
        back_populates="account",
        cascade="all, delete-orphan",
    )

    