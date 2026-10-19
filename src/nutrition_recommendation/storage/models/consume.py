from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models.food import FoodEntity
    from nutrition_recommendation.storage.models.user import UserProfileEntity


class ConsumeEntity(Base):
    __tablename__ = "consumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_profile.id"), nullable=False)
    food_id: Mapped[int] = mapped_column(Integer, ForeignKey("foods.id"), nullable=False)
    eat_time: Mapped[str] = mapped_column(String, nullable=False)
    food: Mapped["FoodEntity"] = relationship()
    user: Mapped["UserProfileEntity"] = relationship(back_populates="consumes")
