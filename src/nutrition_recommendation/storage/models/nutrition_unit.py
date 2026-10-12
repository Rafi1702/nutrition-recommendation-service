from sqlalchemy import Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from nutrition_recommendation.storage.db import Base

class NutritionEntity(Base):
    __tablename__ = "nutrition"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str | None] = mapped_column(String, unique=True, index=True)
    value: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String)

    