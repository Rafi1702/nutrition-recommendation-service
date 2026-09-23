from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import Mapped, relationship

from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models.user import UserProfileEntity

    
class AccountEntity(Base):
    __tablename__ = "account"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password = Column(String)
    child: Mapped["UserProfileEntity"] = relationship("UserProfileEntity", backref="parent")

    