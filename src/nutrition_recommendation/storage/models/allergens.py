from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING
from unittest.mock import Base

from sqlalchemy import Enum as SQLAlchemyEnum, String
from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from storage.models.food import FoodEntity

class AllergensEntity(Base):
    __tablename__ = "allergens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)