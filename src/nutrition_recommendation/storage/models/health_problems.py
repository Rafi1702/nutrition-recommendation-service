from datetime import datetime

from sqlalchemy import String

from nutrition_recommendation.storage.db import Base
from sqlalchemy.orm import Mapped, mapped_column


class HealthProblemEntity(Base):
    """
    HealthProblemEntity represents a health problem entity in the nutrition recommendation system.
    """

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    description: Mapped[str]
    severity: Mapped[str]   
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]

    class Config:
        orm_mode = True