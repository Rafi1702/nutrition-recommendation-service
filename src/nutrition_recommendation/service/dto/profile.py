from pydantic import BaseModel, ConfigDict


class UserProfileResponseDto(BaseModel):
    id: int
    user_id: int
    username: str
    age: int
    gender: str
    weight: int
    height: float | None
    activity: str
    bmi: float | None


class UserProfileUpdateDto(BaseModel):
    model_config = ConfigDict(extra="ignore")

    age: int | None = None
    gender: str | None = None
    weight: int | None = None
    height: float | None = None
    activity: str | None = None


class UserProfileUpdatedResponseDto(BaseModel):
    message: str
    profile: UserProfileResponseDto


class DailyTotalConsumptionResponseDto(BaseModel):
    user_id: int
    breakfast_total: float | int | None
    lunch_total: float | int | None
    dinner_total: float | int | None
