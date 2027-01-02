from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import Enum
from typing import Literal

import numpy as np
from sqlalchemy import and_, func
from sqlalchemy.orm import Session, joinedload
from scipy.optimize import linprog

from nutrition_recommendation.storage.models.consume import ConsumeEntity, MealType
from nutrition_recommendation.storage.models.food import (
    AvailableTimes,
    FoodEntity,
)

FOOD_NUTRIENT_REFERENCE_G = 100.0
MACRO_CALORIE_RATIOS = (0.65, 0.2, 0.15)
MACRO_CALORIES_PER_GRAM = (4.0, 4.0, 9.0)
MAX_RECOMMENDATIONS_PER_MEAL = 20
MACRO_SCORE_WEIGHT = 0.8
TIME_SCORE_WEIGHT = 0.2
DEFAULT_MAX_PORTION_G = 250.0

MealName = Literal["breakfast", "lunch", "dinner"]

MEAL_AVAILABLE_TIMES: dict[MealName, AvailableTimes] = {
    "breakfast": AvailableTimes.MORNING,
    "lunch": AvailableTimes.AFTERNOON,
    "dinner": AvailableTimes.EVENING,
}

MEAL_TYPES: tuple[tuple[MealName, MealType], ...] = (
    ("breakfast", MealType.BREAKFAST),
    ("lunch", MealType.LUNCH),
    ("dinner", MealType.DINNER),
)


def macro_targets_for_calories(
    target_calories: float,
) -> tuple[float, float, float]:
    # return tuple(target_calories * ratio for ratio in MACRO_CALORIE_RATIOS)
    #
    return tuple(
        target_calories * ratio / calories_per_gram
        for ratio, calories_per_gram in zip(
            MACRO_CALORIE_RATIOS, MACRO_CALORIES_PER_GRAM, strict=True
        )
    )


class FoodGroup(Enum):
    ANIMAL_BASED_SIDE_DISH = "animal_based_side_dish"
    PLANT_BASED_SIDE_DISH = "plant_based_side_dish"
    MAIN_DISH = "main_dish"
    FRUIT = "fruit"
    VEGGIE = "veggie"


def map_to_recommend_food_group(entity_group: str) -> FoodGroup | None:
    normalized_group = entity_group.strip().casefold()
    match normalized_group:
        case "serealia" | "umbi berpati":
            return FoodGroup.MAIN_DISH
        case "ikan/kerang/udang dll" | "telur" | "daging" | "susu":
            return FoodGroup.ANIMAL_BASED_SIDE_DISH
        case "kacang-kacangan":
            return FoodGroup.PLANT_BASED_SIDE_DISH
        case "buah":
            return FoodGroup.FRUIT
        case "sayuran":
            return FoodGroup.VEGGIE
        case _:
            return None


def map_food_to_recommendation_group(food: FoodEntity) -> FoodGroup | None:
    if food.group is None:
        return None
    return map_to_recommend_food_group(food.group.name)


@dataclass(frozen=True)
class FoodRecommendationScore:
    food: FoodEntity
    macro_similarity: float
    time_score: float
    recommendation_score: float
    portion_g: float = 0.0
    allocated_macros: tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass(frozen=True)
class FoodPortionAllocation:
    food: FoodEntity
    portion_g: float
    allocated_macros: tuple[float, float, float]
    remaining_macro_error: tuple[float, float, float]


class PersonalizedFoodRulesEngine:
    def __init__(
        self,
        db: Session | None,
        excluded_allergens: set[str] | None = None,
    ) -> None:
        self.db = db
        self.excluded_allergens = excluded_allergens or set()
        self.foods = self.filter_foods() if db is not None else []
        self.scored_foods: list[FoodRecommendationScore] = []

    @staticmethod
    def cosine_similarity(
        food_macros: Iterable[float],
        target_macros: Iterable[float],
    ) -> float:
        food_macro_values = tuple(food_macros)
        target_macro_values = tuple(target_macros)
        if len(food_macro_values) != len(target_macro_values):
            raise ValueError("Food and target macro vectors must have the same length")

        food_vector = np.asarray(food_macro_values, dtype=float)
        target_vector = np.asarray(target_macro_values, dtype=float)
        food_magnitude = float(np.linalg.norm(food_vector))
        target_magnitude = float(np.linalg.norm(target_vector))
        if food_magnitude == 0 or target_magnitude == 0:
            return 0.0
        return float(
            np.dot(food_vector, target_vector) / (food_magnitude * target_magnitude)
        )

    @staticmethod
    def time_score(
        food_available_time: AvailableTimes,
        meal_type: MealName,
    ) -> float:
        ANYTIME_SCORE = 0.5
        meal_available_time = MEAL_AVAILABLE_TIMES.get(meal_type)
        if meal_available_time is None:
            raise ValueError(f"Unsupported meal type: {meal_type}")
        if food_available_time == AvailableTimes.ANYTIME:
            return ANYTIME_SCORE
        return 1.0 if food_available_time == meal_available_time else 0.0

    def food_portion_allocation(
        self,
        recommendations: Iterable[FoodRecommendationScore],
        target_macros: Iterable[float],
        max_portion_g: float = DEFAULT_MAX_PORTION_G,
    ) -> list[FoodPortionAllocation]:
        """Allocate portions with linear programming to minimize macro target error.

        Nutrition values in the food model are stored per 100 g. Returned portions
        are therefore in grams and can be consumed directly as serving sizes.
        """
        recommendation_values = list(recommendations)
        target_macro_values = np.asarray(tuple(target_macros), dtype=float)
        if target_macro_values.shape != (3,) or not np.all(
            np.isfinite(target_macro_values)
        ):
            raise ValueError("Target macros must contain three finite values")
        if np.any(target_macro_values < 0):
            raise ValueError("Target macros cannot be negative")
        if max_portion_g <= 0:
            raise ValueError("Maximum portion must be positive")
        if not recommendation_values:
            return []

        portions = np.zeros(len(recommendation_values), dtype=float)
        if not np.any(target_macro_values > 0):
            return [
                FoodPortionAllocation(
                    food=score.food,
                    portion_g=0.0,
                    allocated_macros=(0.0, 0.0, 0.0),
                    remaining_macro_error=(0.0, 0.0, 0.0),
                )
                for score in recommendation_values
            ]

        # Variables: food portions, positive macro error, negative macro error.
        portion_count = len(recommendation_values)
        variable_count = portion_count + 6
        nutrient_matrix = np.zeros((3, variable_count), dtype=float)
        scales = np.maximum(target_macro_values, 1e-6)

        for index, score in enumerate(recommendation_values):
            food_macros = np.asarray(
                (score.food.carbs, score.food.protein, score.food.fat),
                dtype=float,
            )
            if not np.all(np.isfinite(food_macros)) or np.any(food_macros < 0):
                continue
            nutrient_matrix[:, index] = food_macros / 100.0 / scales

        for macro_index in range(3):
            nutrient_matrix[macro_index, portion_count + macro_index] = -1.0
            nutrient_matrix[macro_index, portion_count + 3 + macro_index] = 1.0

        objective = np.zeros(variable_count, dtype=float)
        objective[portion_count:] = 1.0
        for index, score in enumerate(recommendation_values):
            objective[index] = -1e-6 * score.recommendation_score

        bounds = [(0.0, max_portion_g) for _ in recommendation_values]
        bounds.extend([(0.0, None) for _ in range(6)])
        rhs = target_macro_values / scales

        result = linprog(
            objective,
            A_eq=nutrient_matrix,
            b_eq=rhs,
            bounds=bounds,
            method="highs",
        )
        if result.success:
            portions = np.maximum(result.x[:portion_count], 0.0)

        total_allocated_macros = np.zeros(3, dtype=float)
        for index, score in enumerate(recommendation_values):
            total_allocated_macros += np.asarray(
                (
                    score.food.carbs * portions[index] / 100.0,
                    score.food.protein * portions[index] / 100.0,
                    score.food.fat * portions[index] / 100.0,
                ),
                dtype=float,
            )
        remaining_error = tuple(
            float(round(target - allocated, 4))
            for target, allocated in zip(
                target_macro_values,
                total_allocated_macros,
                strict=True,
            )
        )

        allocations: list[FoodPortionAllocation] = []
        for index, score in enumerate(recommendation_values):
            portion_g = float(round(portions[index], 2))
            allocated_macros = (
                float(round(score.food.carbs * portion_g / 100.0, 4)),
                float(round(score.food.protein * portion_g / 100.0, 4)),
                float(round(score.food.fat * portion_g / 100.0, 4)),
            )
            allocations.append(
                FoodPortionAllocation(
                    food=score.food,
                    portion_g=portion_g,
                    allocated_macros=allocated_macros,
                    remaining_macro_error=remaining_error,
                )
            )

        return allocations

    def allocated_food_portions(
        self,
        recommendations: Iterable[FoodRecommendationScore],
        target_macros: Iterable[float],
        max_portion_g: float = DEFAULT_MAX_PORTION_G,
    ) -> list[FoodPortionAllocation]:
        return self.food_portion_allocation(
            recommendations,
            target_macros,
            max_portion_g,
        )

    def rank_foods(
        self,
        foods: Iterable[FoodEntity],
        target_macros: Iterable[float],
        meal_type: MealName,
    ) -> list[FoodRecommendationScore]:
        target_macro_values = tuple(target_macros)
        scored: list[FoodRecommendationScore] = []

        for food in foods:
            food_macros = (food.carbs, food.protein, food.fat)
            if any(value < 0 for value in food_macros):
                continue

            macro_similarity = self.cosine_similarity(food_macros, target_macro_values)
            t_score = self.time_score(food.available_time, meal_type)
            recommendation_score = (
                MACRO_SCORE_WEIGHT * macro_similarity + TIME_SCORE_WEIGHT * t_score
            )

            scored.append(
                FoodRecommendationScore(
                    food=food,
                    macro_similarity=macro_similarity,
                    time_score=t_score,
                    recommendation_score=recommendation_score,
                )
            )

        scored.sort(
            key=lambda item: (
                -item.recommendation_score,
                -item.macro_similarity,
                item.food.group_id,
            )
        )
        self.scored_foods = scored
        return scored

    # This method to resolve the portion based on "Isi Piringku" convention
    def pick_food_based_on_plate_consumption(
        self,
        foods: Iterable[FoodEntity],
        target_macros: Iterable[float],
        meal_type: MealName,
    ) -> list[FoodRecommendationScore]:
        ranked = self.rank_foods(foods, target_macros, meal_type)
        allocations = self.food_portion_allocation(ranked, target_macros)
        allocated_by_food_id = {
            allocation.food.id: allocation for allocation in allocations
        }
        return [
            replace(
                score,
                portion_g=allocated_by_food_id[score.food.id].portion_g,
                allocated_macros=allocated_by_food_id[score.food.id].allocated_macros,
            )
            for score in ranked
            if score.food.id in allocated_by_food_id
        ]

    @staticmethod
    def evaluate_food(food: FoodEntity, allergens: set[str]) -> bool:
        if not allergens:
            return True

        food_description_fields = (
            food.name,
            food.group.name if food.group is not None else "",
            food.type.name if food.type is not None else "",
        )
        food_description = " ".join(
            field for field in food_description_fields if field
        ).casefold()

        return not any(allergen in food_description for allergen in allergens)

    def filter_foods(
        self,
    ) -> list[FoodEntity]:
        if self.db is None:
            return []

        foods = (
            self.db.query(FoodEntity)
            .options(
                joinedload(FoodEntity.group),
                joinedload(FoodEntity.type),
            )
            .filter(
                FoodEntity.total_calories > 0,
                and_(FoodEntity.group_id >= 1, FoodEntity.group_id <= 8),
            )
            .order_by(FoodEntity.group_id)
            .all()
        )

        return [
            food for food in foods if self.evaluate_food(food, self.excluded_allergens)
        ]

    def today_consumed_macros(
        self,
        profile_id: int,
        meal_type: MealType,
    ) -> np.ndarray:
        today = datetime.now(UTC).date().isoformat()
        consumes = (
            self.db.query(ConsumeEntity)
            .options(joinedload(ConsumeEntity.food))
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == meal_type,
                func.date(ConsumeEntity.consumed_at) == today,
            )
            .all()
        )

        macros = np.zeros(3, dtype=float)
        for consume in consumes:
            scale = consume.portion_g / FOOD_NUTRIENT_REFERENCE_G
            macros += (
                np.array(
                    (consume.food.carbs, consume.food.protein, consume.food.fat),
                    dtype=float,
                )
                * scale
            )
        return macros

    def recommend_meal_foods(
        self,
        foods: list[FoodEntity],
        remaining_macros: np.ndarray,
        meal_type: MealName,
        limit: int = MAX_RECOMMENDATIONS_PER_MEAL,
    ) -> list[FoodRecommendationScore]:
        if not np.any(remaining_macros > 0):
            return []

        ranked = self.rank_foods(
            foods,
            remaining_macros,
            meal_type,
        )[:limit]
        return ranked

    @staticmethod
    def _group_recommendations_by_food_group(
        meal_recommendations: list[FoodRecommendationScore],
    ) -> dict[FoodGroup, list[FoodRecommendationScore]]:
        grouped = {food_group: [] for food_group in FoodGroup}

        seen_food_ids: set[int] = set()
        for score in meal_recommendations:
            if score.food.id in seen_food_ids:
                continue

            food_group = map_food_to_recommendation_group(score.food)
            if food_group is None:
                continue

            seen_food_ids.add(score.food.id)
            grouped[food_group].append(score)

        return grouped

    # this method is last step to build recommendation
    def build_meal_recommendations(
        self,
        profile_id: int,
        meal_type: MealType,
        meal_needs: dict[str, float | None],
        limit: int,
    ) -> dict[FoodGroup, list[FoodRecommendationScore]]:
        meal_names: list[tuple[MealType, MealName]] = [
            (MealType.BREAKFAST, "breakfast"),
            (MealType.LUNCH, "lunch"),
            (MealType.DINNER, "dinner"),
        ]

        selected_meal_name: MealName | None = None
        for configured_meal_type, configured_meal_name in meal_names:
            if configured_meal_type == meal_type:
                selected_meal_name = configured_meal_name
                break

        if selected_meal_name is None:
            raise ValueError(f"Unsupported meal type: {meal_type}")

        target_calories = meal_needs.get(selected_meal_name)
        if target_calories is None or target_calories <= 0:
            raise ValueError(
                f"A positive calorie target is required for {selected_meal_name}"
            )
        print(f"Target calories for {selected_meal_name}: {target_calories}")
        target_macros = np.array(
            macro_targets_for_calories(target_calories),
            dtype=float,
        )
        print(f"Target macros for {selected_meal_name}: {target_macros}")
        consumed_macros = self.today_consumed_macros(profile_id, meal_type)
        remaining_macros = np.maximum(0.0, target_macros - consumed_macros)
        ranked_meals = self.recommend_meal_foods(
            self.foods,
            remaining_macros,
            selected_meal_name,
            limit,
        )
        allocations = self.food_portion_allocation(
            ranked_meals,
            remaining_macros,
        )
        allocated_by_food_id = {
            allocation.food.id: allocation for allocation in allocations
        }
        ranked_meals = [
            replace(
                score,
                portion_g=allocated_by_food_id[score.food.id].portion_g,
                allocated_macros=allocated_by_food_id[score.food.id].allocated_macros,
            )
            for score in ranked_meals
            if score.food.id in allocated_by_food_id
        ]

        return self._group_recommendations_by_food_group(ranked_meals)
