from pydantic import BaseModel, ConfigDict

from .response import ResponseDto


class UserProfileDataDto(BaseModel):
    id: int
    user_id: int
    username: str
    age: int
    gender: str
    weight: int
    height: float | None
    activity: str
    bmi: float | None
    bmr: float | None
    needs: dict[str, float | None]


class UserProfileUpdateDto(BaseModel):
    model_config = ConfigDict(extra="ignore")

    age: int | None = None
    gender: str | None = None
    weight: int | None = None
    height: float | None = None
    activity: str | None = None


class UserProfileResponseDto(ResponseDto[UserProfileDataDto]):
    data: UserProfileDataDto | None


class UserProfileUpdatedResponseDto(ResponseDto[UserProfileDataDto]):
    data: UserProfileDataDto


class DailyTotalConsumptionDataDto(BaseModel):
    user_id: int
    breakfast_total: float | int | None
    lunch_total: float | int | None
    dinner_total: float | int | None


class DailyTotalConsumptionResponseDto(ResponseDto[DailyTotalConsumptionDataDto]):
    data: DailyTotalConsumptionDataDto
