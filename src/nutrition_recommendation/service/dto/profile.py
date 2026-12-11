from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from .response import ResponseDto


class UserProfileDataDto(BaseModel):
    id: int
    user_id: int
    username: str
    birth: date
    age: int
    gender: str
    weight: int
    height: int
    activity: str
    bmi: float | None
    bmr: float | None
    needs: dict[str, float | None]
    allergen_ids: list[int]


class UserProfileRequestFieldsDto(BaseModel):
    model_config = ConfigDict(extra="ignore")

    gender: str | None = None
    weight: int | None = None
    height: int | None = None
    activity: str | None = None
    allergen_ids: list[int] = Field(default_factory=list)


class UserProfileCreateDto(UserProfileRequestFieldsDto):
    birth: date
    gender: str
    weight: int = Field(gt=0)
    height: int = Field(gt=0)


class UserProfileUpdateDto(UserProfileRequestFieldsDto):
    age: int | None = Field(default=None, gt=0)


class UserProfileResponseDto(ResponseDto[UserProfileDataDto]):
    data: UserProfileDataDto | None


class UserProfileCreatedResponseDto(ResponseDto[UserProfileDataDto]):
    data: UserProfileDataDto


class UserProfileUpdatedResponseDto(ResponseDto[UserProfileDataDto]):
    data: UserProfileDataDto


class DailyTotalConsumptionDataDto(BaseModel):
    user_id: int
    breakfast_total: float | int | None
    lunch_total: float | int | None
    dinner_total: float | int | None


class DailyTotalConsumptionResponseDto(ResponseDto[DailyTotalConsumptionDataDto]):
    data: DailyTotalConsumptionDataDto
