from __future__ import annotations

import enum
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Integer, String, DateTime, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from nutrition_recommendation.storage.db import Base

if TYPE_CHECKING:
    from nutrition_recommendation.storage.models import (
        AccountEntity,
        AllergensEntity,
        ConsumeEntity,
    )

class GenderEnum(enum.Enum):
    MALE = "male"
    FEMALE = "female"


class ActivityLevel(enum.Enum):
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    VERY_ACTIVE = "very_active"
    EXTRA_ACTIVE = "extra_active"


user_profile_allergens = Table(
    "user_profile_allergens",
    Base.metadata,
    Column(
        "user_profile_id",
        Integer,
        ForeignKey("user_profile.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "allergen_id",
        Integer,
        ForeignKey("allergens.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class UserProfileEntity(Base):
    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    birth: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    gender: Mapped[str] = mapped_column(String, nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    activity: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default=ActivityLevel.SEDENTARY.value,
        server_default=ActivityLevel.SEDENTARY.value,
    )
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey("account.id"), nullable=False)
    account: Mapped["AccountEntity"] = relationship("AccountEntity", back_populates="child")
    consumes: Mapped[list["ConsumeEntity"]] = relationship(
        "ConsumeEntity",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    allergens: Mapped[list["AllergensEntity"]] = relationship(
        "AllergensEntity",
        secondary=user_profile_allergens,
    )

    @validates("birth")
    def validate_birth(self, key: str, value: datetime) -> datetime:
        if value.date() > date.today():
            raise ValueError("birth must not be in the future")
        return value

    @validates("gender")
    def validate_gender(self, key: str, value: str) -> str:
        try:
            return GenderEnum(value).value
        except ValueError as error:
            allowed_values = ", ".join(gender.value for gender in GenderEnum)
            raise ValueError(f"gender must be one of: {allowed_values}") from error

    @validates("weight")
    def validate_weight(self, key: str, value: int) -> int:
        if value is None or value <= 0:
            raise ValueError("weight must be greater than zero kilograms")
        return value

    @validates("height")
    def validate_height(self, key: str, value: int) -> int:
        if value is None:
            raise ValueError("height is required")
        if value <= 0:
            raise ValueError("height must be greater than zero centimeters")
        return value

    @validates("activity")
    def validate_activity(self, key: str, value: str) -> str:
        try:
            return ActivityLevel(value).value
        except ValueError as error:
            allowed_values = ", ".join(level.value for level in ActivityLevel)
            raise ValueError(f"activity must be one of: {allowed_values}") from error

    def __repr__(self):
        return (
            f"<UserProfileEntity(id={self.id}, user_id={self.user_id}, birth={self.birth}, "
            f"gender={self.gender}, weight={self.weight}, account_id={self.account_id})>"
        )

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.account_id,
            "age": self.get_age(),
            "gender": self.gender,
            "weight": self.weight,
            "height": self.height,
            "activity": self.activity or ActivityLevel.SEDENTARY.value,
            "bmi": self.get_bmi(),
            "bmr": self.get_bmr(),
            "needs": self.get_daily_calorie_distribution(),
        }

    def get_bmi(self) -> float | None:
        """Calculate BMI using weight in kilograms and height in centimeters."""
        if self.height is None:
            return None
        if self.height <= 0:
            raise ValueError("Height must be greater than zero centimeters")
        return round(self.weight / (self.height / 100) ** 2, 2)

    def get_bmr(self) -> float | None:
        """Calculate BMR in kcal/day using the Revised Harris-Benedict equation."""
        if self.height is None:
            return None
        if self.height <= 0:
            raise ValueError("Height must be greater than zero centimeters")
        if self.weight <= 0:
            raise ValueError("Weight must be greater than zero kilograms")
        age = self.get_age()
        if age <= 0:
            raise ValueError("Age must be greater than zero years")

        gender = self.gender.lower()
        if gender == GenderEnum.MALE.value:
            bmr = (
                88.362
                + 13.397 * self.weight
                + 4.799 * self.height
                - 5.677 * age
            )
        elif gender == GenderEnum.FEMALE.value:
            bmr = (
                447.593
                + 9.247 * self.weight
                + 3.098 * self.height
                - 4.330 * age
            )
        else:
            raise ValueError(f"Unsupported gender for BMR calculation: {self.gender}")

        return round(bmr, 2)

    def get_activity_multiplier(self) -> float:
        """Return the multiplier associated with this profile's activity level."""
        multipliers = {
            ActivityLevel.SEDENTARY.value: 1.2,
            ActivityLevel.LIGHT.value: 1.375,
            ActivityLevel.MODERATE.value: 1.55,
            ActivityLevel.VERY_ACTIVE.value: 1.725,
            ActivityLevel.EXTRA_ACTIVE.value: 1.9,
        }
        activity = self.activity or ActivityLevel.SEDENTARY.value
        try:
            return multipliers[activity]
        except KeyError as error:
            raise ValueError(f"Unsupported activity level: {activity}") from error

    def get_tdee(self) -> float | None:
        """Estimate daily energy expenditure using the profile's activity level."""
        bmr = self.get_bmr()
        if bmr is None:
            return None
        return round(bmr * self.get_activity_multiplier(), 2)

    def get_daily_calorie_distribution(self) -> dict[str, float | None]:
        """Return the recommended daily calorie distribution for breakfast, lunch, and dinner."""
        tdee = self.get_tdee()
        if tdee is None:
            return {"breakfast": None, "lunch": None, "dinner": None}
        return {
            "breakfast": round(tdee * 0.25, 2),
            "lunch": round(tdee * 0.35, 2),
            "dinner": round(tdee * 0.40, 2),
        }

    def get_age(self) -> int:
        """Calculate age based on the birth date."""
        today = datetime.today()
        age = today.year - self.birth.year
        if (today.month, today.day) < (self.birth.month, self.birth.day):
            age -= 1
        return age
