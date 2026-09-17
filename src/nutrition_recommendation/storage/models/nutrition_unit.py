from sqlalchemy import Column, String
from sqlmodel import Float, Integer
from nutrition_recommendation.storage.db import Base

class NutritionEntity(Base):
    __tablename__ = "nutrition"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    value = Column(Float)
    unit = Column(String)

    