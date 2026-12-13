from datetime import datetime

from sqlalchemy import DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlmodel import ForeignKey

from storage.db import Base


class UserHealthProblemEntity(Base):
    __tablename__ = "user_health_problems"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("user_profiles.id"))
    health_problem_id: Mapped[int] = mapped_column(Integer, ForeignKey("health_problems.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.timezone.utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.timezone.utc, onupdate=datetime.timezone.utc)

    account = relationship("UserProfileEntity", back_populates="health_problems")
    health_problem = relationship("HealthProblemEntity", back_populates="user_health_problems")