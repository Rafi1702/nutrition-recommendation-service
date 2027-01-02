from enum import Enum

from nutrition_recommendation.storage.db import Base
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship


class AvailableTimes(Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    ANYTIME = "anytime"


high_sugar_groups = (5, 11)


"""

---One to Many--- A Parent can have two or more children.
---Many to one--- Those 3 children can have a single Parent

Both are similar. This can be used according to the need. If you want to find children for a particular parent, then you can go with One-To-Many. Or else, want to find parents for twins, you may go with Many-To-One.
https://stackoverflow.com/questions/4601703/difference-between-one-to-many-and-many-to-one-relationship
"""


class FoodGroupEntity(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[int] = mapped_column(String(100), nullable=False)
    foods: Mapped[list["FoodEntity"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<FoodGroupEntity(id={self.id}, name={self.name})>"


class FoodTypeEntity(Base):
    __tablename__ = "types"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[int] = mapped_column(String(100), nullable=False)
    foods: Mapped[list["FoodEntity"]] = relationship(
        back_populates="type", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<FoodTypeEntity(id={self.id}, name={self.name})>"


class FoodEntity(Base):
    __tablename__ = "foods"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    carbs: Mapped[float] = mapped_column(Float, nullable=False)
    protein: Mapped[float] = mapped_column(Float, nullable=False)
    fat: Mapped[float] = mapped_column(Float, nullable=False)
    fibre: Mapped[float] = mapped_column(Float, nullable=True)
    high_sugar: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    total_calories: Mapped[int] = mapped_column(Integer, nullable=False)
    water: Mapped[float] = mapped_column(Float, nullable=False)
    available_time: Mapped[AvailableTimes] = mapped_column(
        SQLAlchemyEnum(
            AvailableTimes,
            values_callable=lambda enum_type: [member.value for member in enum_type],
            name="availabletimes",
            native_enum=False,
            create_constraint=True,
        ),
        nullable=False,
        default=AvailableTimes.ANYTIME,
        server_default=AvailableTimes.ANYTIME.value,
    )
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("groups.id"), nullable=False
    )
    group: Mapped["FoodGroupEntity"] = relationship(back_populates="foods")
    type_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("types.id"), nullable=False
    )
    type: Mapped["FoodTypeEntity"] = relationship(back_populates="foods")

    def __init__(
        self,
        name: str,
        carbs: float,
        protein: float,
        fat: float,
        fibre: float | None,
        high_sugar: bool,
        total_calories: int,
        water: float,
        available_time: AvailableTimes,
        group_id: int,
        type_id: int,
    ):
        self.name = name
        self.carbs = carbs
        self.protein = protein
        self.fat = fat
        self.fibre = fibre
        self.high_sugar = high_sugar
        self.total_calories = total_calories
        self.water = water
        self.available_time = available_time
        self.group_id = group_id
        self.type_id = type_id

    # this method is just assumption
    def is_high_sugar(self) -> bool:
        biggest_complex_composition = max(self.carbs, self.protein, self.fat)
        return any(
            [
                biggest_complex_composition == self.carbs,
                self.high_sugar,
                self.group_id in high_sugar_groups,
            ]
        )

    @property
    def food_group(self) -> str:
        return self.group.name if self.group is not None else ""

    def __repr__(self):
        return f"<FoodEntity(id={self.id}, name={self.name}, carbs={self.carbs}, protein={self.protein}, fat={self.fat}, high_sugar={self.high_sugar}, total_calories={self.total_calories}, water={self.water}, available_time={self.available_time}, group_id={self.group_id}, type_id={self.type_id})>"

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "carbs": self.carbs,
            "protein": self.protein,
            "fat": self.fat,
            "high_sugar": self.high_sugar,
            "total_calories": self.total_calories,
            "water": self.water,
            "available_time": self.available_time.value,
            "group_id": self.group_id,
            "type_id": self.type_id,
        }
