import enum

from sqlalchemy import Column, ForeignKey, Integer, String

from nutrition_recommendation.storage.db import Base

class GenderEnum(enum.Enum):
    MALE = "male"
    FEMALE = "female"

class UserProfileEntity(Base):
    __tablename__ = "user_profile"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String, nullable=False)
    weight = Column(Integer, nullable=False)
    account_id = Column(Integer, ForeignKey("account.id"), nullable=False)

    def __repr__(self):
        return f"<UserProfileEntity(id={self.id}, user_id={self.user_id}, age={self.age}, gender={self.gender}, weight={self.weight}, account_id={self.account_id})>"

    def to_dict(self):
        #TODO : Calculate BMI and add it to the dictionary
        return {
            "id": self.id,
            "user_id": self.user_id,
            "age": self.age,
            "gender": self.gender,
            "weight": self.weight,
            "bmi": None
        }
