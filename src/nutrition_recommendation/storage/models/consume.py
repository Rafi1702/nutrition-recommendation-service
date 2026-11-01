from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy import DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models.food import FoodEntity
    from nutrition_recommendation.storage.models.user import UserProfileEntity


class MealType(Enum):
    BREAKFAST = 1
    LUNCH = 2
    DINNER = 3


class ConsumeEntity(Base):
    __tablename__ = "consumes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_profile.id"), nullable=False)
    food_id: Mapped[int] = mapped_column(Integer, ForeignKey("foods.id"), nullable=False)
    meal_type: Mapped[MealType] = mapped_column(
        SQLAlchemyEnum(
            MealType,
            values_callable=lambda enum_type: [str(member.value) for member in enum_type],
            name="mealtype",
            native_enum=False,
            create_constraint=True,
        ),
        nullable=False,
    )
    portion_g: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=lambda: datetime.now(UTC),
    )
    food: Mapped["FoodEntity"] = relationship()
    user: Mapped["UserProfileEntity"] = relationship(back_populates="consumes")
