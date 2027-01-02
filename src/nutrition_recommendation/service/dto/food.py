from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from .response import CursorPageDataDto, ResponseDto

if TYPE_CHECKING:
    from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
        FoodRecommendationScore,
    )


class FoodResponseDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    carbs: float
    protein: float
    fat: float
    high_sugar: bool
    total_calories: int
    water: float
    group_id: int
    type_id: int
    food_group: str = ""


class FoodRecommendationFoodDto(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    carbs: float
    protein: float
    fat: float
    high_sugar: bool
    total_calories: int
    water: float
    group_id: int
    type_id: int


class FoodListDataDto(CursorPageDataDto[FoodResponseDto]):
    pass


class FoodListResponseDto(ResponseDto[FoodListDataDto]):
    data: FoodListDataDto


class FoodRecommendationItemDto(BaseModel):
    food: FoodRecommendationFoodDto
    similarity_score: float
    food_group: str = ""


def food_recommendation_item_from_score(
    score: "FoodRecommendationScore",
) -> FoodRecommendationItemDto:
    return FoodRecommendationItemDto(
        food=FoodRecommendationFoodDto.model_validate(score.food),
        similarity_score=round(score.macro_similarity, 4),
        food_group=score.food.food_group,
    )


class FoodRecommendationDataDto(BaseModel):
    main_dish: list[FoodRecommendationItemDto] = Field(default_factory=list)
    animal_based_side_dish: list[FoodRecommendationItemDto] = Field(
        default_factory=list
    )
    plant_based_side_dish: list[FoodRecommendationItemDto] = Field(default_factory=list)
    fruit: list[FoodRecommendationItemDto] = Field(default_factory=list)
    veggie: list[FoodRecommendationItemDto] = Field(default_factory=list)


class FoodRecommendationResponseDto(ResponseDto[FoodRecommendationDataDto]):
    data: FoodRecommendationDataDto


class AllocatedFoodPortionDto(BaseModel):
    food: FoodRecommendationFoodDto
    portion_g: float
    allocated_macros: tuple[float, float, float]
    similarity_score: float
    food_group: str = ""


class AllocatedFoodPortionsDataDto(BaseModel):
    items: list[AllocatedFoodPortionDto] = Field(default_factory=list)


class AllocatedFoodPortionsResponseDto(
    ResponseDto[AllocatedFoodPortionsDataDto]
):
    data: AllocatedFoodPortionsDataDto
