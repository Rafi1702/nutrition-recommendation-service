from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from nutrition_recommendation.storage.db import Base


class AllergensEntity(Base):
    __tablename__ = "allergens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)