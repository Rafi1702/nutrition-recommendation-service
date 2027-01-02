from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from nutrition_recommendation.storage.db import Base


class AllergensKeywordsEntity(Base):
    __tablename__ = "allergens_keywords"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    allergen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("allergens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    keyword: Mapped[str] = mapped_column(String(255), nullable=False)
    allergen: Mapped["AllergensEntity"] = relationship(back_populates="keywords")

    @property
    def normalized_keyword(self) -> str | None:
        return (
            self.keyword.strip().casefold() if isinstance(self.keyword, str) else None
        )
