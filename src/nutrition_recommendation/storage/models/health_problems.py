from datetime import datetime
import enum as Enum
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy import  String, Text

from nutrition_recommendation.storage.db import Base
from sqlalchemy.orm import Mapped, mapped_column


class HealthSeverity(Enum):
    """
    Enum representing the severity levels of health problems.
    """
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"

class HealthProblemEntity(Base):
    """
    HealthProblemEntity represents a health problem entity in the nutrition recommendation system.
    """
    __tablename__ = "health_problems"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[HealthSeverity] = mapped_column(
      SQLAlchemyEnum(
          HealthSeverity,
          values_callable=lambda enum_type: [
              member.value for member in enum_type
          ],
          name="health_severity",
          native_enum=False,
          create_constraint=True,
      ),
      nullable=False,
      default=HealthSeverity.MILD,
      server_default=HealthSeverity.MILD.value
    )
    created_at: Mapped[datetime] = mapped_column(nullable=False)
    updated_at: Mapped[datetime] = mapped_column(nullable=False)

    def __repr__(self) -> str:
        return f"<HealthProblemEntity(id={self.id}, name='{self.name}', severity='{self.severity}')>"
