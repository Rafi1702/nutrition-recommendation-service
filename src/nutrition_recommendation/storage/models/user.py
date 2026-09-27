from __future__ import annotations

import enum
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models import AccountEntity, ConsumeEntity

class GenderEnum(enum.Enum):
    MALE = "male"
    FEMALE = "female"


class UserProfileEntity(Base):
    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("account.id"), nullable=False)
    account: Mapped["AccountEntity"] = relationship("AccountEntity", back_populates="child")
    consumes: Mapped[list["ConsumeEntity"]] = relationship(
        "ConsumeEntity",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return (
            f"<UserProfileEntity(id={self.id}, user_id={self.user_id}, age={self.age}, "
            f"gender={self.gender}, weight={self.weight}, account_id={self.account_id})>"
        )

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "age": self.age,
            "gender": self.gender,
            "weight": self.weight,
            "bmi": None,
        }

