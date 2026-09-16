from nutrition_recommendation.storage.db import Base
from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

class FoodGroupEntity(Base):
  __tablename__ = "groups"
  id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
  name: Mapped[int] = mapped_column(String(100), nullable=False)
  foods: Mapped[list["FoodEntity"]] = relationship(
      back_populates="group", cascade="all, delete-orphan"
  )

class FoodTypeEntity(Base):
  __tablename__ = "types"
  id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
  name: Mapped[int] = mapped_column(String(100), nullable=False)
  foods: Mapped[list["FoodEntity"]] = relationship(
        back_populates="type", cascade="all, delete-orphan"
    )

class FoodEntity(Base):
  __tablename__ = "foods"
  id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
  name: Mapped[str] = mapped_column(String(100), nullable=False)
  carbs: Mapped[str] = mapped_column(Integer, nullable=False)
  protein: Mapped[str] = mapped_column(Integer, nullable=False)
  fat: Mapped[str] = mapped_column(Integer, nullable=False) 
  group_id: Mapped[int] = mapped_column(
      Integer, ForeignKey("groups.id"), nullable=False
  )
  group: Mapped["FoodGroupEntity"] = relationship(back_populates="foods")
  type_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("types.id"), nullable=False
  )
  type: Mapped["FoodTypeEntity"] = relationship(back_populates="foods")
  