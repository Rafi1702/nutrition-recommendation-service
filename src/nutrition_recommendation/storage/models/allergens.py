from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base


class AllergensEntity(Base):
    __tablename__ = "allergens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    keywords: Mapped[list["AllergensKeywordsEntity"]] = relationship(
        back_populates="allergen",
        cascade="all, delete-orphan",
    )

    @property
    def normalized_name(self) -> str | None:
        return self.name.strip().casefold() if isinstance(self.name, str) else None
