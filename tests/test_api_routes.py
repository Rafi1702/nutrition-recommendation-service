from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
import numpy as np
from fastapi import HTTPException, Request
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.consume import (
    ConsumeLogsDeleteRequestDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.dto.profile import (
    UserProfileCreateDto,
    UserProfileUpdateDto,
)
from nutrition_recommendation.service.routes import (
    allergens,
    consume,
    foods,
    profile,
    recommendations,
)
from nutrition_recommendation.service.routes.rules.personalized_food_rules import (
    FoodGroup,
    PersonalizedFoodRulesEngine,
    macro_targets_for_calories,
    map_to_recommend_food_group,
)
from nutrition_recommendation.service.routes.rules.allergen_rules import (
    expand_user_allergens,
)
from nutrition_recommendation.service import app, utils
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models import (
    AccountEntity,
    AllergensEntity,
    AllergensKeywordsEntity,
    AvailableTimes,
    ConsumeEntity,
    FoodEntity,
    FoodGroupEntity,
    MealType,
)
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.models.health_problems import (
    HealthProblemEntity,
    HealthSeverity,
)
from nutrition_recommendation.storage.seeders import seeds


@pytest.fixture
def api_db_session(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield session_local


@pytest.mark.parametrize(
    ("meals", "expected_meal_types"),
    [
        ([{"food_ids": [1], "meal_type": 1}], [MealType.BREAKFAST]),
        (
            [
                {"food_ids": [1, 2], "meal_type": 1},
                {"food_ids": [3], "meal_type": 2},
                {"food_ids": [4], "meal_type": 3},
            ],
            [MealType.BREAKFAST, MealType.LUNCH, MealType.DINNER],
        ),
    ],
)
def test_consume_request_accepts_snake_case_meal_payloads(
    meals, expected_meal_types
):
    request = ConsumeRequestDto.model_validate(
        {"meals": meals, "consumed_at": "2026-01-15"}
    )

    assert [meal.meal_type for meal in request.meals] == expected_meal_types
    assert [meal.food_ids for meal in request.meals] == [
        meal["food_ids"] for meal in meals
    ]
    assert request.consumed_at == "2026-01-15"


def test_openapi_documents_bearer_auth_for_protected_routes_only():
    schema = app.openapi()

    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
    }
    assert schema["paths"]["/consume/analytics/monthly"]["get"]["security"] == [
        {"HTTPBearer": []}
    ]
    assert schema["paths"]["/consume/me"]["delete"]["security"] == [
        {"HTTPBearer": []}
    ]
    assert "security" not in schema["paths"]["/auth/sign_in"]["post"]


@pytest.mark.asyncio
async def test_allergens_support_cursor_and_unpaginated_lists(api_db_session):
    with api_db_session() as session:
        session.add_all(
            AllergensEntity(name=f"Allergen {allergen_id}")
            for allergen_id in range(1, 5)
        )
        session.commit()

    with api_db_session() as db:
        first_page = await allergens.get_allergens(db=db, cursor=None, limit=2)
        second_page = await allergens.get_allergens(
            db=db,
            cursor=first_page.data.next_cursor,
            limit=2,
        )
        all_allergens = await allergens.get_all_allergens(db=db)

    assert [allergen.id for allergen in first_page.data.items] == [1, 2]
    assert first_page.data.has_more is True
    assert [allergen.id for allergen in second_page.data.items] == [3, 4]
    assert second_page.data.has_more is False
    assert second_page.data.next_cursor is None
    assert [allergen.id for allergen in all_allergens.data.items] == [1, 2, 3, 4]
    assert all_allergens.message == "Allergens retrieved successfully"


def test_allergen_seeder_is_idempotent_and_fills_missing_names(
    api_db_session, monkeypatch
):
    with api_db_session() as session:
        session.add_all(
            [
                AllergensEntity(name="susu"),
                AllergensEntity(name="custom allergen"),
            ]
        )
        session.commit()

    monkeypatch.setattr(seeds, "SessionLocal", api_db_session)

    assert seeds.run_seeding_allergens() == 8
    assert seeds.run_seeding_allergens() == 0

    with api_db_session() as session:
        names = {
            allergen.name for allergen in session.query(AllergensEntity).all()
        }

    assert names == {
        "susu",
        "telur",
        "kacang tanah",
        "kacang pohon",
        "gandum",
        "kedelai",
        "ikan",
        "kerang-kerangan",
        "wijen",
        "custom allergen",
    }


def test_allergen_keyword_seeder_is_idempotent(api_db_session, monkeypatch):
    monkeypatch.setattr(seeds, "SessionLocal", api_db_session)

    seeds.run_seeding_allergens()
    assert seeds.run_seeding_allergens_keywords() == 12
    assert seeds.run_seeding_allergens_keywords() == 0

    with api_db_session() as session:
        keywords = {
            (keyword.allergen.name, keyword.keyword)
            for keyword in session.query(AllergensKeywordsEntity).all()
        }

    assert len(keywords) == 12
    assert all(keyword == keyword.lower() for _, keyword in keywords)
    assert ("susu", "krim") in keywords
    assert ("kacang pohon", "biji jambu monyet") in keywords
    assert ("gandum", "roti") in keywords


def test_health_problem_seeder_is_idempotent_and_uses_indonesian_data(
    api_db_session, monkeypatch
):
    monkeypatch.setattr(seeds, "SessionLocal", api_db_session)

    assert seeds.run_seeding_health_problems() == 10
    assert seeds.run_seeding_health_problems() == 0

    with api_db_session() as session:
        problems = session.query(HealthProblemEntity).all()

    assert len(problems) == 10
    assert {problem.name for problem in problems} == {
        name for name, _, _ in seeds.HEALTH_PROBLEM_SEEDS
    }
    assert all(problem.description for problem in problems)
    assert all(
        problem.description == description
        for problem in problems
        for name, description, _ in seeds.HEALTH_PROBLEM_SEEDS
        if problem.name == name
    )
    assert all(
        problem.severity == severity
        for problem in problems
        for name, _, severity in seeds.HEALTH_PROBLEM_SEEDS
        if problem.name == name
    )
    assert all(problem.created_at == problem.updated_at for problem in problems)
    assert HealthSeverity.MILD in {
        problem.severity for problem in problems
    }


def test_allergen_rule_engine_uses_seeded_keywords(api_db_session):
    with api_db_session() as session:
        allergen = AllergensEntity(name="Susu")
        allergen.keywords.append(
            AllergensKeywordsEntity(keyword="LAKTOSA")
        )
        session.add(allergen)
        session.commit()

        assert expand_user_allergens(session, ["susu"]) == {"susu", "laktosa"}


def test_seed_consume_dates_include_30_days_before_through_today():
    today = date(2026, 11, 26)

    seed_dates = seeds._get_seed_consume_dates(today)

    assert len(seed_dates) == 31
    assert seed_dates[0] == today - timedelta(days=30)
    assert seed_dates[-1] == today
    assert all(
        (next_date - current_date).days == 1
        for current_date, next_date in zip(seed_dates, seed_dates[1:])
    )


@pytest.mark.asyncio
async def test_foods_use_id_cursor_pagination(api_db_session):
    with api_db_session() as session:
        session.add_all(
            FoodEntity(
                name=f"Food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                high_sugar=food_id == 1,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, 5)
        )
        session.commit()

    with api_db_session() as db:
        first_page = await foods.get_foods(db=db, cursor=None, limit=2)
        second_page = await foods.get_foods(
            db=db, cursor=first_page.data.next_cursor, limit=2
        )

    assert [food.id for food in first_page.data.items] == [1, 2]
    assert first_page.data.items[0].high_sugar is True
    assert first_page.data.items[1].high_sugar is False
    assert first_page.data.has_more is True
    assert [food.id for food in second_page.data.items] == [3, 4]
    assert second_page.data.has_more is False
    assert second_page.data.next_cursor is None


@pytest.mark.asyncio
async def test_food_recommendations_use_current_profile_needs_per_meal(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="recommendation-user")
        main_group = FoodGroupEntity(name="Serealia")
        session.add_all([account, main_group])
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(user_profile)
        session.add_all(
            [
                FoodEntity(
                    name="Morning food",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.MORNING,
                    group_id=main_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Afternoon food",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.AFTERNOON,
                    group_id=main_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Evening food",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.EVENING,
                    group_id=main_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Anytime food",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=main_group.id,
                    type_id=1,
                ),
            ]
        )
        session.commit()
        account_id = account.id

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        result = await recommendations.recommend_foods(
            user_profile=user_profile, db=db, limit=2
        )

    assert result.message == "Food recommendations retrieved successfully"
    recommendation_groups = (
        result.data.main_dish,
        result.data.animal_based_side_dish,
        result.data.plant_based_side_dish,
        result.data.fruit,
        result.data.veggie,
    )
    assert any(recommendation_groups)
    recommendation_items = [
        item for group_items in recommendation_groups for item in group_items
    ]
    assert all(
        set(item.model_dump())
        == {"food", "similarity_score", "food_group"}
        for item in recommendation_items
    )
    assert all(
        "food_group" not in item.food.model_dump()
        for item in recommendation_items
    )


def test_food_group_mapping_places_fruit_and_vegetables_in_their_own_groups():
    assert map_to_recommend_food_group("Buah") == FoodGroup.FRUIT
    assert map_to_recommend_food_group("Sayuran") == FoodGroup.VEGGIE
    assert map_to_recommend_food_group("buah") == FoodGroup.FRUIT
    assert map_to_recommend_food_group(" sayuran ") == FoodGroup.VEGGIE


def test_food_recommendations_return_top_five_scored_foods_per_meal():
    foods = [
        FoodEntity(
            name=f"Macro match {food_id}",
            carbs=15,
            protein=6,
            fat=4,
            fibre=None,
            high_sugar=False,
            total_calories=120,
            water=5,
            available_time=AvailableTimes.ANYTIME,
            group_id=1,
            type_id=1,
        )
        for food_id in range(1, 13)
    ]
    for food_id, food in enumerate(foods, start=1):
        food.id = food_id

    rules = PersonalizedFoodRulesEngine(db=None)
    result = rules.recommend_meal_foods(
        foods,
        np.array(macro_targets_for_calories(1200)),
        "breakfast",
        limit=5,
    )

    assert len(result) == 5
    assert [item.food.id for item in result] == list(range(1, 6))
    limited_result = rules.recommend_meal_foods(
        foods,
        np.array(macro_targets_for_calories(1200)),
        "breakfast",
        limit=3,
    )
    assert [item.food.id for item in limited_result] == list(range(1, 4))


def test_rule_engine_weights_macro_similarity_with_meal_time():
    foods = []
    for food_id, name, macros, available_time in [
        (1, "Evening match", (3, 1, 1), AvailableTimes.EVENING),
        (2, "Morning match", (3, 0, 1), AvailableTimes.MORNING),
        (3, "Anytime match", (3, 1, 1), AvailableTimes.ANYTIME),
        (4, "Afternoon match", (3, 1, 1), AvailableTimes.AFTERNOON),
    ]:
        food = FoodEntity(
            name=name,
            carbs=macros[0],
            protein=macros[1],
            fat=macros[2],
            fibre=None,
            high_sugar=False,
            total_calories=100,
            water=0,
            available_time=available_time,
            group_id=1,
            type_id=1,
        )
        food.id = food_id
        foods.append(food)

    rules = PersonalizedFoodRulesEngine(db=None)
    breakfast_ranked = rules.rank_foods(
        foods,
        target_macros=(3, 1, 1),
        meal_type="breakfast",
    )
    lunch_ranked = rules.rank_foods(
        foods,
        target_macros=(3, 1, 1),
        meal_type="lunch",
    )

    assert breakfast_ranked[0].food.name == "Morning match"
    assert lunch_ranked[0].food.name == "Afternoon match"
    assert breakfast_ranked[1].food.name == "Anytime match"
    assert lunch_ranked[1].food.name == "Anytime match"
    assert breakfast_ranked[0].recommendation_score == pytest.approx(
        0.8 * breakfast_ranked[0].macro_similarity + 0.2
    )
    assert breakfast_ranked[1].time_score == pytest.approx(0.5)
    assert lunch_ranked[1].time_score == pytest.approx(0.5)


def test_cosine_similarity_numpy():
    similarity = PersonalizedFoodRulesEngine.cosine_similarity(
        (1, 0, 1),
        (1, 0, 1),
    )
    assert similarity == pytest.approx(1.0)

    orthogonal = PersonalizedFoodRulesEngine.cosine_similarity(
        (1, 0, 0),
        (0, 1, 0),
    )
    assert orthogonal == pytest.approx(0.0)

    zero = PersonalizedFoodRulesEngine.cosine_similarity(
        (0, 0, 0),
        (1, 1, 1),
    )
    assert zero == pytest.approx(0.0)


def test_cosine_similarity_rejects_mismatched_lengths():
    with pytest.raises(
        ValueError,
        match="same length",
    ):
        PersonalizedFoodRulesEngine.cosine_similarity((1, 2), (1,))


def test_linear_programming_allocates_food_portions_for_target_macros():
    food = FoodEntity(
        name="Exact macro food",
        carbs=10,
        protein=5,
        fat=2,
        fibre=None,
        high_sugar=False,
        total_calories=78,
        water=0,
        available_time=AvailableTimes.ANYTIME,
        group_id=1,
        type_id=1,
    )
    food.id = 1
    rules = PersonalizedFoodRulesEngine(db=None)
    ranked = rules.rank_foods(
        [food],
        target_macros=(10, 5, 2),
        meal_type="breakfast",
    )

    allocations = rules.food_portion_allocation(
        ranked,
        target_macros=(10, 5, 2),
    )

    assert len(allocations) == 1
    assert allocations[0].portion_g == pytest.approx(100.0, abs=0.01)
    assert allocations[0].allocated_macros == pytest.approx((10.0, 5.0, 2.0))
    assert allocations[0].remaining_macro_error == pytest.approx((0.0, 0.0, 0.0))


def test_linear_programming_returns_zero_portions_when_target_is_zero():
    food = FoodEntity(
        name="No target food",
        carbs=10,
        protein=5,
        fat=2,
        fibre=None,
        high_sugar=False,
        total_calories=78,
        water=0,
        available_time=AvailableTimes.ANYTIME,
        group_id=1,
        type_id=1,
    )
    food.id = 1
    rules = PersonalizedFoodRulesEngine(db=None)
    ranked = rules.rank_foods(
        [food],
        target_macros=(0, 0, 0),
        meal_type="lunch",
    )

    allocations = rules.food_portion_allocation(ranked, (0, 0, 0))

    assert allocations[0].portion_g == 0.0
    assert allocations[0].allocated_macros == (0.0, 0.0, 0.0)


@pytest.mark.asyncio
async def test_food_recommendations_return_empty_lists_when_no_foods_are_available(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="no-food-recommendation-user")
        session.add(account)
        session.flush()
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=account.id,
            )
        )
        session.commit()
        account_id = account.id

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        result = await recommendations.recommend_foods(
            user_profile=user_profile, db=db, limit=5
        )

    assert result.message == "Food recommendations retrieved successfully"
    assert result.data.main_dish == []
    assert result.data.animal_based_side_dish == []
    assert result.data.plant_based_side_dish == []
    assert result.data.fruit == []
    assert result.data.veggie == []
    assert not hasattr(result.data, "next_cursor")
    assert not hasattr(result.data, "has_more")


@pytest.mark.asyncio
async def test_allocated_portions_route_returns_empty_list_when_no_foods_are_available(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="empty-allocated-portions-user")
        session.add(account)
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(user_profile)
        session.commit()
        account_id = account.id

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        result = await recommendations.recommend_allocated_portions(
            user_profile=user_profile,
            db=db,
            limit=5,
        )

    assert result.message == "Allocated food portions retrieved successfully"
    assert result.data.items == []


@pytest.mark.asyncio
async def test_food_recommendations_rank_full_catalog_and_filter_allergens(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="paginated-recommendation-user")
        milk = AllergensEntity(name="milk")
        main_group = FoodGroupEntity(name="Serealia")
        session.add_all([account, milk, main_group])
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
            allergens=[milk],
        )
        session.add(user_profile)
        session.add_all(
            [
                *[
                    FoodEntity(
                        name=f"Milk food {food_id}",
                        carbs=12,
                        protein=8,
                        fat=4,
                        fibre=None,
                        high_sugar=False,
                        total_calories=120,
                        water=5,
                        available_time=AvailableTimes.ANYTIME,
                        group_id=main_group.id,
                        type_id=1,
                    )
                    for food_id in range(20)
                ],
                FoodEntity(
                    name="Rice",
                    carbs=28,
                    protein=3,
                    fat=1,
                    fibre=None,
                    high_sugar=False,
                    total_calories=130,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=main_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Chicken",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=main_group.id,
                    type_id=1,
                ),
            ]
        )
        session.commit()
        account_id = account.id

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        result = await recommendations.recommend_foods(
            user_profile=user_profile, db=db, limit=5
        )

    recommendation_items = [
        item
        for meal_items in (
            result.data.main_dish,
            result.data.animal_based_side_dish,
            result.data.plant_based_side_dish,
            result.data.fruit,
            result.data.veggie,
        )
        for item in meal_items
    ]
    assert "Chicken" in {item.food.name for item in recommendation_items}
    assert all(not item.food.name.startswith("Milk") for item in recommendation_items)
    assert not hasattr(result.data, "next_cursor")
    assert not hasattr(result.data, "has_more")


@pytest.mark.asyncio
async def test_food_recommendations_are_filtered_by_each_users_allergens(
    api_db_session,
):
    with api_db_session() as session:
        allergen_user = AccountEntity(username="allergen-recommendation-user")
        unrestricted_user = AccountEntity(username="unrestricted-recommendation-user")
        milk = AllergensEntity(name="Susu")
        milk.keywords.append(AllergensKeywordsEntity(keyword="laktosa"))
        dairy_group = FoodGroupEntity(name="Susu")
        produce_group = FoodGroupEntity(name="Buah")
        session.add_all(
            [
                allergen_user,
                unrestricted_user,
                milk,
                dairy_group,
                produce_group,
            ]
        )
        session.flush()
        session.add_all(
            [
                UserProfileEntity(
                    birth=datetime(1996, 1, 1),
                    gender="male",
                    weight=70,
                    height=175,
                    account_id=allergen_user.id,
                    allergens=[milk],
                ),
                UserProfileEntity(
                    birth=datetime(1996, 1, 1),
                    gender="male",
                    weight=70,
                    height=175,
                    account_id=unrestricted_user.id,
                ),
                FoodEntity(
                    name="Neutral item",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=dairy_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Safe option",
                    carbs=28,
                    protein=3,
                    fat=1,
                    fibre=None,
                    high_sugar=False,
                    total_calories=130,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=produce_group.id,
                    type_id=1,
                ),
                FoodEntity(
                    name="Laktosa option",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=None,
                    high_sugar=False,
                    total_calories=120,
                    water=5,
                    available_time=AvailableTimes.ANYTIME,
                    group_id=produce_group.id,
                    type_id=1,
                ),
            ]
        )
        session.commit()
        allergen_user_id = allergen_user.id
        unrestricted_user_id = unrestricted_user.id

    with api_db_session() as db:
        allergen_user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == allergen_user_id)
            .one()
        )
        allergen_result = await recommendations.recommend_foods(
            user_profile=allergen_user_profile,
            db=db,
            limit=5,
        )
        unrestricted_user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == unrestricted_user_id)
            .one()
        )
        unrestricted_result = await recommendations.recommend_foods(
            user_profile=unrestricted_user_profile,
            db=db,
            limit=5,
        )

    allergen_food_names = {
        item.food.name
        for meal_items in (
            allergen_result.data.main_dish,
            allergen_result.data.animal_based_side_dish,
            allergen_result.data.plant_based_side_dish,
            allergen_result.data.fruit,
            allergen_result.data.veggie,
        )
        for item in meal_items
    }
    unrestricted_food_names = {
        item.food.name
        for meal_items in (
            unrestricted_result.data.main_dish,
            unrestricted_result.data.animal_based_side_dish,
            unrestricted_result.data.plant_based_side_dish,
            unrestricted_result.data.fruit,
            unrestricted_result.data.veggie,
        )
        for item in meal_items
    }
    assert "Neutral item" not in allergen_food_names
    assert "Neutral item" in unrestricted_food_names
    assert "Laktosa option" not in allergen_food_names
    assert "Laktosa option" in unrestricted_food_names
    assert "Safe option" in allergen_food_names


@pytest.mark.asyncio
async def test_food_recommendations_subtract_todays_consumed_portion(
    api_db_session, monkeypatch
):
    with api_db_session() as session:
        account = AccountEntity(username="remaining-nutrients-user")
        session.add(account)
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(user_profile)
        food = FoodEntity(
            name="Consumed food",
            carbs=20,
            protein=10,
            fat=5,
            fibre=None,
            high_sugar=False,
            total_calories=165,
            water=0,
            available_time=AvailableTimes.ANYTIME,
            group_id=1,
            type_id=1,
        )
        session.add(food)
        session.flush()
        session.add(
            ConsumeEntity(
                user_id=user_profile.id,
                food_id=food.id,
                meal_type=MealType.BREAKFAST,
                portion_g=50,
                consumed_at=datetime.now(UTC),
            )
        )
        session.commit()
        account_id = account.id
        profile_id = user_profile.id

    remaining_macros_by_meal: dict[str, tuple[float, float, float]] = {}
    recommend_meal_foods = PersonalizedFoodRulesEngine.recommend_meal_foods

    def capture_remaining_macros(self, foods, remaining_macros, meal_type, limit=5):
        remaining_macros_by_meal[meal_type] = tuple(remaining_macros)
        return recommend_meal_foods(self, foods, remaining_macros, meal_type, limit)

    monkeypatch.setattr(
        PersonalizedFoodRulesEngine,
        "recommend_meal_foods",
        capture_remaining_macros,
    )
    with api_db_session() as db:
        await recommendations.recommend_foods(
            user_profile=db.query(UserProfileEntity).filter_by(id=profile_id).one(),
            db=db,
            limit=5,
        )
        user_profile = db.query(UserProfileEntity).filter_by(id=profile_id).one()
        meal_targets = user_profile.get_daily_calorie_distribution()

    assert set(remaining_macros_by_meal) == {"breakfast"}
    breakfast_target = meal_targets["breakfast"]
    assert remaining_macros_by_meal["breakfast"] == pytest.approx(
        (
            breakfast_target * 0.5 / 4 - 10,
            breakfast_target * 0.2 / 4 - 5,
            breakfast_target * 0.3 / 9 - 2.5,
        )
    )
    remaining_macros_by_meal.clear()

    with api_db_session() as db:
        await recommendations.recommend_foods(
            user_profile=db.query(UserProfileEntity).filter_by(id=profile_id).one(),
            db=db,
            meal_type="lunch",
            limit=5,
        )

    assert set(remaining_macros_by_meal) == {"lunch"}
    lunch_target = meal_targets["lunch"]
    assert remaining_macros_by_meal["lunch"] == pytest.approx(
        (
            lunch_target * 0.5 / 4,
            lunch_target * 0.2 / 4,
            lunch_target * 0.3 / 9,
        )
    )


@pytest.mark.asyncio
async def test_profile_update_rejects_clearing_required_height(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="incomplete-recommendation-user")
        session.add(account)
        session.flush()
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=account.id,
            )
        )
        session.commit()
        account_id = account.id

    with api_db_session() as db, pytest.raises(HTTPException) as error:
        await profile.update_user_profile(
            updated_profile=UserProfileUpdateDto(height=None),
            user_profile=db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one(),
            db=db,
        )

    assert error.value.status_code == 422
    assert error.value.detail == "height is required"


@pytest.mark.asyncio
async def test_consume_logs_can_be_created_listed_and_filtered(api_db_session):
    consumed_at = datetime(2026, 1, 15, tzinfo=UTC)
    consumed_date = consumed_at.date().isoformat()
    with api_db_session() as session:
        account = AccountEntity(username="replace-consume-logs-user")
        session.add(account)
        session.flush()
        profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(profile)
        session.flush()
        profile_id = profile.id
        account_id = account.id
        session.add_all(
            FoodEntity(
                name=f"Food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, 6)
        )
        session.flush()
        session.add_all(
            [
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=1,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at,
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=4,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at,
                ),
                ConsumeEntity(
                    user_id=profile_id, food_id=2, meal_type=MealType.LUNCH
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=5,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at,
                ),
            ]
        )
        session.commit()

    with api_db_session() as db:
        result = await consume.consume_foods(
            ConsumeRequestDto.model_validate(
                {
                    "meals": [{"food_ids": [3, 2], "meal_type": 1}],
                    "portion_g": 250,
                    "consumed_at": consumed_date,
                }
            ),
            request=SimpleNamespace(
                state=SimpleNamespace(user_id=str(account_id))
            ),
            db=db,
        )
        logs = await consume.get_consume_logs(db=db, mealtype=None)
        breakfast_logs = await consume.get_consume_logs(
            db=db, mealtype=MealType.BREAKFAST
        )
        filtered_first_page = await consume.filter_consume_logs(
            db=db, meal_type=MealType.BREAKFAST, cursor=None, limit=3
        )
        filtered_second_page = await consume.filter_consume_logs(
            db=db,
            meal_type=MealType.BREAKFAST,
            cursor=filtered_first_page.data.next_cursor,
            limit=3,
        )

    assert result.message == "Consumption logs updated successfully."
    assert [
        (group.meal_type, [log.food.id for log in group.consumes])
        for group in result.data.items
    ] == [("breakfast", [1, 4, 5, 3, 2])]
    result_logs = result.data.items[0].consumes
    assert [log.portion_g for log in result_logs] == [100, 100, 100, 250, 250]
    assert all(log.consumed_at is not None for log in result_logs)
    assert {
        log.model_dump(mode="json")["consumed_at"] for log in result_logs
    } == {"2026-01-15"}
    general_consumed_at = {
        log.model_dump(mode="json")["consumed_at"]
        for group in logs.data.items
        for log in group.consumes
        if log.consumed_at is not None
    }
    assert general_consumed_at
    assert all(
        date.fromisoformat(consumed_date).isoformat() == consumed_date
        for consumed_date in general_consumed_at
    )
    assert [
        (group.meal_type, [log.food.id for log in group.consumes])
        for group in logs.data.items
    ] == [
        ("breakfast", [1, 4, 5, 3, 2]),
        ("lunch", [2]),
    ]
    assert [
        log.food.id for log in breakfast_logs.data.items[0].consumes
    ] == [1, 4, 5, 3, 2]
    assert not hasattr(logs.data, "next_cursor")
    assert not hasattr(logs.data, "has_more")
    assert [
        log.food.id
        for log in filtered_first_page.data.items[0].consumes
    ] == [1, 4, 5]
    assert filtered_first_page.data.has_more is True
    assert [
        log.food.id
        for log in filtered_second_page.data.items[0].consumes
    ] == [3, 2]
    assert filtered_second_page.data.has_more is False
    assert filtered_second_page.data.next_cursor is None
    assert all(
        group.meal_type == "breakfast"
        for group in (
            filtered_first_page.data.items + filtered_second_page.data.items
        )
    )


@pytest.mark.asyncio
async def test_consume_post_batches_meals_and_food_ids(api_db_session):
    consumed_at = datetime(2026, 1, 15, 12, tzinfo=UTC)
    with api_db_session() as session:
        account = AccountEntity(username="batch-consume-logs-user")
        session.add(account)
        session.flush()
        profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(profile)
        session.add_all(
            FoodEntity(
                name=f"Batch food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, 6)
        )
        session.flush()
        profile_id = profile.id
        account_id = account.id
        session.add_all(
            [
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=5,
                    meal_type=MealType.DINNER,
                    consumed_at=consumed_at,
                ),
            ]
        )
        session.commit()

    with api_db_session() as db:
        result = await consume.consume_foods(
            ConsumeRequestDto(
                meals=[
                    {"meal_type": 1, "food_ids": [2]},
                    {"meal_type": 2, "food_ids": [2]},
                ],
                portion_g=250,
                consumed_at=consumed_at.date().isoformat(),
            ),
            request=SimpleNamespace(
                state=SimpleNamespace(user_id=str(account_id))
            ),
            db=db,
        )
        dinner_logs = (
            db.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == MealType.DINNER,
            )
            .all()
        )

    assert [
        (group.meal_type, [log.food.id for log in group.consumes])
        for group in result.data.items
    ] == [
        ("breakfast", [2]),
        ("lunch", [2]),
    ]
    assert all(
        log.portion_g == 250
        for group in result.data.items
        for log in group.consumes
    )
    assert len(dinner_logs) == 1
    assert dinner_logs[0].food_id == 5


@pytest.mark.asyncio
async def test_consume_post_appends_and_empty_meals_do_not_clear_existing_logs(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="clear-consume-logs-user")
        session.add(account)
        session.flush()
        profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(profile)
        session.add_all(
            FoodEntity(
                name=f"Replace food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in (1, 2)
        )
        session.flush()
        profile_id = profile.id
        account_id = account.id
        session.add_all(
            [
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=1,
                    meal_type=MealType.BREAKFAST,
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=2,
                    meal_type=MealType.LUNCH,
                ),
            ]
        )
        session.commit()

    with api_db_session() as db:
        with pytest.raises(HTTPException) as error:
            await consume.consume_foods(
                ConsumeRequestDto(
                    meals=[
                        {"food_ids": [999], "meal_type": MealType.BREAKFAST}
                    ],
                ),
                request=SimpleNamespace(
                    state=SimpleNamespace(user_id=str(account_id))
                ),
                db=db,
            )
        assert error.value.status_code == 404
        assert (
            db.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == MealType.BREAKFAST,
            )
            .count()
            == 1
        )

        result = await consume.consume_foods(
            ConsumeRequestDto(
                meals=[{"food_ids": [], "meal_type": MealType.BREAKFAST}],
            ),
            request=SimpleNamespace(
                state=SimpleNamespace(user_id=str(account_id))
            ),
            db=db,
        )
        lunch_logs = (
            db.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == MealType.LUNCH,
            )
            .all()
        )

    assert len(result.data.items) == 1
    assert result.data.items[0].meal_type == "breakfast"
    assert [log.food.id for log in result.data.items[0].consumes] == [1]
    assert len(lunch_logs) == 1
    assert lunch_logs[0].food_id == 2


@pytest.mark.asyncio
async def test_consume_post_appends_only_to_requested_meal_and_consumption_date(
    api_db_session,
):
    consumed_at = datetime(2026, 1, 15, 12, tzinfo=UTC)
    consumed_date = consumed_at.date().isoformat()
    with api_db_session() as session:
        account = AccountEntity(username="date-scoped-consume-logs-user")
        session.add(account)
        session.flush()
        profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(profile)
        session.add_all(
            FoodEntity(
                name=f"Date-scoped food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in (1, 2, 3, 4)
        )
        session.flush()
        profile_id = profile.id
        account_id = account.id
        session.add_all(
            [
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=1,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at.replace(hour=8),
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=2,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at.replace(hour=9),
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=3,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=consumed_at.replace(day=16),
                ),
                ConsumeEntity(
                    user_id=profile_id,
                    food_id=4,
                    meal_type=MealType.LUNCH,
                    consumed_at=consumed_at.replace(hour=10),
                ),
            ]
        )
        session.commit()
        existing_ids = [
            row.id
            for row in session.query(ConsumeEntity)
            .filter(
                ConsumeEntity.user_id == profile_id,
                ConsumeEntity.meal_type == MealType.BREAKFAST,
                func.date(ConsumeEntity.consumed_at) == "2026-01-15",
            )
            .order_by(ConsumeEntity.id)
            .all()
        ]

    with api_db_session() as db:
        result = await consume.consume_foods(
            ConsumeRequestDto(
                meals=[{"food_ids": [3], "meal_type": MealType.BREAKFAST}],
                consumed_at=consumed_date,
            ),
            request=SimpleNamespace(
                state=SimpleNamespace(user_id=str(account_id))
            ),
            db=db,
        )
        all_logs = (
            db.query(ConsumeEntity)
            .filter(ConsumeEntity.user_id == profile_id)
            .order_by(ConsumeEntity.id)
            .all()
        )

    assert len(result.data.items) == 1
    breakfast_logs = result.data.items[0].consumes
    assert result.data.items[0].meal_type == "breakfast"
    assert [log.food.id for log in breakfast_logs] == [1, 2, 3]
    assert [log.id for log in breakfast_logs[:2]] == existing_ids
    assert breakfast_logs[2].id not in existing_ids
    assert all(log.consumed_at == consumed_at.date() for log in breakfast_logs)
    assert [
        (log.food_id, log.meal_type, log.consumed_at.date()) for log in all_logs
    ] == [
        (1, MealType.BREAKFAST, consumed_at.date()),
        (2, MealType.BREAKFAST, consumed_at.date()),
        (3, MealType.BREAKFAST, consumed_at.replace(day=16).date()),
        (4, MealType.LUNCH, consumed_at.date()),
        (3, MealType.BREAKFAST, consumed_at.date()),
    ]


@pytest.mark.asyncio
async def test_consume_logs_only_return_authenticated_users_records(api_db_session):
    with api_db_session() as session:
        session.add(AccountEntity(username="consume-logs-no-profile"))
        session.flush()
        current_account = AccountEntity(username="consume-logs-current")
        other_account = AccountEntity(username="consume-logs-other")
        session.add_all([current_account, other_account])
        session.flush()
        current_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=other_account.id,
        )
        session.add_all([current_profile, other_profile])
        session.flush()
        current_profile_id = current_profile.id
        other_profile_id = other_profile.id
        current_account_id = current_account.id
        session.add_all(
            FoodEntity(
                name=f"Food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, 5)
        )
        session.flush()
        session.add_all(
            [
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=1,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=other_profile_id,
                    food_id=2,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=3,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 16, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=4,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=2,
                    meal_type=MealType.LUNCH,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
            ]
        )
        session.commit()

    request = SimpleNamespace(
        state=SimpleNamespace(user_id=str(current_account_id))
    )
    with api_db_session() as db:
        all_logs = await consume.get_consume_logs(db=db)
        filtered_logs = await consume.filter_consume_logs(
            db=db, meal_type=MealType.BREAKFAST, cursor=None, limit=20
        )
        first_page = await consume.get_user_consume_logs(
            request,
            meal_type="BREAKFAST",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=None,
            limit=1,
            db=db,
        )
        second_page = await consume.get_user_consume_logs(
            request,
            meal_type="1",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=first_page.data.next_cursor,
            limit=1,
            db=db,
        )
        third_page = await consume.get_user_consume_logs(
            request,
            meal_type="1",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=second_page.data.next_cursor,
            limit=1,
            db=db,
        )
        date_filtered = await consume.get_user_consume_logs(
            request,
            meal_type="BREAKFAST",
            consumed_at=date(2026, 1, 15),
            start_date=None,
            end_date=None,
            cursor=None,
            limit=20,
            db=db,
        )
        grouped_page = await consume.get_user_consume_logs(
            request,
            meal_type=None,
            group_by="consumed_at",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=None,
            limit=1,
            db=db,
        )
        grouped_second_page = await consume.get_user_consume_logs(
            request,
            meal_type=None,
            group_by="consumed_at",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=grouped_page.data.next_cursor,
            limit=1,
            db=db,
        )

    assert [
        log.food.id
        for group in all_logs.data.items
        for log in group.consumes
    ] == [1, 2, 3, 4, 2]
    assert [
        log.food.id
        for group in filtered_logs.data.items
        for log in group.consumes
    ] == [1, 2, 3, 4]
    assert [
        log.food.id
        for group in first_page.data.items
        for log in group.consumes
    ] == [3]
    assert first_page.data.has_more is True
    assert first_page.data.next_cursor is not None
    assert isinstance(first_page.data.next_cursor, str)
    assert [
        log.food.id
        for group in second_page.data.items
        for log in group.consumes
    ] == [4]
    assert second_page.data.has_more is True
    assert second_page.data.next_cursor is not None
    assert [
        log.food.id
        for group in third_page.data.items
        for log in group.consumes
    ] == [1]
    assert third_page.data.has_more is False
    assert third_page.data.next_cursor is None
    assert [
        log.food.id
        for group in date_filtered.data.items
        for log in group.consumes
    ] == [4, 1]
    assert date_filtered.data.has_more is False
    assert date_filtered.data.next_cursor is None
    assert grouped_page.data.items[0].consumed_at == date(2026, 1, 16)
    assert [
        log.food.id for log in grouped_page.data.items[0].consumes
    ] == [3]
    assert grouped_page.data.next_cursor == "260115"
    assert grouped_page.data.has_more is True
    assert grouped_second_page.data.items[0].consumed_at == date(2026, 1, 15)
    assert [
        (log.meal_type, log.food.id)
        for log in grouped_second_page.data.items[0].consumes
    ] == [("lunch", 2), ("breakfast", 4), ("breakfast", 1)]
    assert grouped_second_page.data.has_more is False


@pytest.mark.parametrize(
    ("consumed_at", "start_date", "end_date"),
    [
        (None, date(2026, 1, 16), date(2026, 1, 15)),
        (date(2026, 1, 15), date(2026, 1, 15), None),
    ],
)
@pytest.mark.asyncio
async def test_consume_logs_reject_invalid_date_filter_combinations(
    consumed_at, start_date, end_date
):
    request = SimpleNamespace(state=SimpleNamespace(user_id="1"))
    with pytest.raises(HTTPException) as error:
        await consume.get_user_consume_logs(
            request,
            meal_type="1",
            consumed_at=consumed_at,
            start_date=start_date,
            end_date=end_date,
            cursor=None,
            limit=20,
            db=None,
        )

    assert error.value.status_code == 422


@pytest.mark.asyncio
async def test_consume_logs_can_be_deleted_from_grouped_results_by_single_or_batch_ids(
    api_db_session,
):
    with api_db_session() as session:
        current_account = AccountEntity(username="consume-delete-current")
        other_account = AccountEntity(username="consume-delete-other")
        session.add_all([current_account, other_account])
        session.flush()
        current_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="female",
            weight=60,
            height=165,
            account_id=other_account.id,
        )
        session.add_all([current_profile, other_profile])
        session.flush()
        food = FoodEntity(
            name="Consume deletion food",
            carbs=1,
            protein=2,
            fat=3,
            total_calories=4,
            water=5,
            group_id=1,
            type_id=1,
        )
        session.add(food)
        session.flush()
        food_id = food.id
        current_profile_id = current_profile.id
        current_account_id = current_account.id
        other_profile_id = other_profile.id
        session.add_all(
            [
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=food_id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=food_id,
                    meal_type=MealType.LUNCH,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=food_id,
                    meal_type=MealType.DINNER,
                    consumed_at=datetime(2026, 1, 16, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile_id,
                    food_id=food_id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 17, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=other_profile_id,
                    food_id=food_id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 1, 15, tzinfo=UTC),
                ),
            ]
        )
        session.commit()
        other_consume_id = (
            session.query(ConsumeEntity.id)
            .filter(ConsumeEntity.user_id == other_profile_id)
            .scalar()
        )

    request = Request(
        {
            "type": "http",
            "state": {"user_id": str(current_account_id)},
        }
    )
    with api_db_session() as db:
        grouped_page = await consume.get_user_consume_logs(
            request,
            meal_type=None,
            group_by="consumed_at",
            consumed_at=None,
            start_date=None,
            end_date=None,
            cursor=None,
            limit=20,
            db=db,
        )
        grouped_ids = [
            log.id
            for group in grouped_page.data.items
            for log in group.consumes
        ]
        batch_result = await consume.delete_user_consume_logs(
            request,
            ConsumeLogsDeleteRequestDto(ids=grouped_ids[:2]),
            db=db,
        )
        single_result = await consume.delete_user_consume_logs(
            request,
            ConsumeLogsDeleteRequestDto(ids=[grouped_ids[2]]),
            db=db,
        )

        assert batch_result.data.deleted_ids == grouped_ids[:2]
        assert single_result.data.deleted_ids == [grouped_ids[2]]
        with pytest.raises(HTTPException) as error:
            await consume.delete_user_consume_logs(
                request,
                ConsumeLogsDeleteRequestDto(ids=[grouped_ids[3], other_consume_id]),
                db=db,
            )
        assert error.value.status_code == 404

        remaining_ids = {
            consume_id
            for (consume_id,) in db.query(ConsumeEntity.id).all()
        }

    assert remaining_ids == {grouped_ids[3], other_consume_id}


@pytest.mark.asyncio
async def test_daily_total_consumption_aggregates_current_profile_by_meal(api_db_session):
    with api_db_session() as session:
        current_account = AccountEntity(username="current")
        other_account = AccountEntity(username="other")
        session.add_all([current_account, other_account])
        session.flush()

        current_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="female",
            weight=60,
            height=165,
            account_id=other_account.id,
        )
        session.add_all([current_profile, other_profile])
        session.flush()

        session.add_all(
            [
                FoodEntity(
                    name=f"Food {food_id}",
                    carbs=1,
                    protein=2,
                    fat=3,
                    total_calories=calories,
                    water=5,
                    group_id=1,
                    type_id=1,
                )
                for food_id, calories in enumerate([100, 250, 900], start=1)
            ]
        )
        session.flush()
        session.add_all(
            [
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=1,
                    meal_type=MealType.BREAKFAST,
                ),
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=2,
                    meal_type=MealType.LUNCH,
                ),
                ConsumeEntity(
                    user_id=other_profile.id,
                    food_id=3,
                    meal_type=MealType.BREAKFAST,
                ),
            ]
        )
        session.commit()
        current_account_id = current_account.id

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == current_account_id)
            .one()
        )
        result = await profile.get_daily_total_consumption(
            user_profile=user_profile,
            db=db,
        )

    assert result.message == "Daily consumption retrieved successfully"
    assert result.data.user_id == current_account_id
    assert result.data.breakfast_total == 100
    assert result.data.lunch_total == 250
    assert result.data.dinner_total == 0


@pytest.mark.asyncio
async def test_monthly_consumption_analytics_scales_portions_and_reports_consistency(
    api_db_session,
):
    with api_db_session() as session:
        current_account = AccountEntity(username="monthly-analytics-current")
        other_account = AccountEntity(username="monthly-analytics-other")
        session.add_all([current_account, other_account])
        session.flush()
        current_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="female",
            weight=60,
            height=165,
            account_id=other_account.id,
        )
        session.add_all([current_profile, other_profile])
        session.flush()
        food = FoodEntity(
            name="Monthly analytics food",
            carbs=20,
            protein=10,
            fat=5,
            fibre=2,
            total_calories=150,
            water=30,
            group_id=1,
            type_id=1,
        )
        session.add(food)
        session.flush()
        session.add_all(
            [
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=food.id,
                    meal_type=MealType.BREAKFAST,
                    portion_g=50,
                    consumed_at=datetime(2024, 2, 1, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=food.id,
                    meal_type=MealType.DINNER,
                    portion_g=200,
                    consumed_at=datetime(2024, 2, 29, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=food.id,
                    meal_type=MealType.LUNCH,
                    portion_g=100,
                    consumed_at=datetime(2024, 1, 31, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=current_profile.id,
                    food_id=food.id,
                    meal_type=MealType.LUNCH,
                    portion_g=100,
                    consumed_at=datetime(2024, 3, 1, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=other_profile.id,
                    food_id=food.id,
                    meal_type=MealType.LUNCH,
                    portion_g=100,
                    consumed_at=datetime(2024, 2, 15, tzinfo=UTC),
                ),
            ]
        )
        session.commit()
        account_id = current_account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        result = await consume.get_monthly_consumption_analytics(
            request=request,
            year=2024,
            month=2,
            db=db,
        )

    assert result.data.days_in_month == 29
    assert result.data.days_logged == 2
    assert result.data.consistency_percentage == pytest.approx(6.9)
    assert result.data.monthly_totals.model_dump() == {
        "carbs": 50,
        "protein": 25,
        "fat": 12.5,
        "fibre": 5,
        "total_calories": 375,
        "water": 75,
    }
    assert len(result.data.daily_intake) == 29
    assert result.data.daily_intake[0].consumed is True
    assert result.data.daily_intake[0].nutrients.carbs == 10
    assert result.data.daily_intake[1].consumed is False
    assert result.data.daily_intake[1].nutrients.carbs == 0
    assert result.data.daily_intake[-1].nutrients.carbs == 40


@pytest.mark.asyncio
async def test_get_user_profile_returns_none_when_account_has_no_profile(api_db_session):
    with api_db_session() as db:
        account = AccountEntity(username="no-profile", password="hashed")
        db.add(account)
        db.commit()
        account_id = account.id

        request = SimpleNamespace(
            state=SimpleNamespace(user_id=str(account_id))
        )
        result = await profile.get_user_profile(request, db=db)

    assert result.message == "User profile not found"
    assert result.data is None


@pytest.mark.asyncio
async def test_get_user_profile_returns_birth(api_db_session):
    with api_db_session() as db:
        account = AccountEntity(username="profile-with-birth")
        allergens = [AllergensEntity(name="milk"), AllergensEntity(name="nuts")]
        db.add(account)
        db.flush()
        profile_allergens = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="female",
            weight=60,
            height=165,
            account_id=account.id,
            allergens=allergens,
        )
        db.add(profile_allergens)
        db.commit()
        expected_allergen_ids = [allergen.id for allergen in allergens]
        request = SimpleNamespace(
            state=SimpleNamespace(user_id=str(account.id))
        )

        result = await profile.get_user_profile(request, db=db)

    assert result.data.birth == date(1996, 1, 1)
    assert result.data.allergen_ids == expected_allergen_ids


@pytest.mark.asyncio
async def test_create_user_profile_uses_authenticated_account_and_allergens(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="new-profile-user")
        allergens = [AllergensEntity(name="milk"), AllergensEntity(name="nuts")]
        session.add_all([account, *allergens])
        session.commit()
        account_id = account.id
        allergen_ids = [allergen.id for allergen in allergens]

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        result = await profile.create_user_profile(
            request,
            UserProfileCreateDto(
                birth=date(1996, 1, 1),
                gender="female",
                weight=60,
                height=165,
                activity="moderate",
                allergen_ids=allergen_ids,
            ),
            db=db,
        )
        stored_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        stored_allergen_ids = {
            allergen.id for allergen in stored_profile.allergens
        }

    assert result.message == "User profile created successfully"
    assert result.data.user_id == account_id
    assert result.data.username == "new-profile-user"
    assert result.data.birth == date(1996, 1, 1)
    assert result.data.gender == "female"
    assert result.data.weight == 60
    assert stored_profile.birth == datetime(1996, 1, 1)
    assert stored_profile.activity == "moderate"
    assert stored_allergen_ids == set(allergen_ids)


@pytest.mark.asyncio
async def test_create_user_profile_maps_entity_validation_to_unprocessable_entity(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="invalid-gender-profile")
        session.add(account)
        session.commit()
        account_id = account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db, pytest.raises(HTTPException) as error:
        await profile.create_user_profile(
            request,
            UserProfileCreateDto(
                birth=date(1996, 1, 1),
                gender="other",
                weight=70,
                height=175,
            ),
            db=db,
        )

    assert error.value.status_code == 422
    assert error.value.detail == "gender must be one of: male, female"


@pytest.mark.asyncio
async def test_create_user_profile_rejects_duplicate_and_unknown_allergens(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="existing-profile-user")
        account_without_profile = AccountEntity(username="invalid-allergen-user")
        session.add_all([account, account_without_profile])
        session.flush()
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=account.id,
            )
        )
        session.commit()
        account_id = account.id
        account_without_profile_id = account_without_profile.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        with pytest.raises(HTTPException) as duplicate_error:
            await profile.create_user_profile(
                request,
                UserProfileCreateDto(
                    birth=date(1996, 1, 1),
                    gender="female",
                    weight=60,
                    height=165,
                ),
                db=db,
            )

    assert duplicate_error.value.status_code == 409

    request = SimpleNamespace(
        state=SimpleNamespace(user_id=str(account_without_profile_id))
    )
    with api_db_session() as db:
        with pytest.raises(HTTPException) as invalid_allergen_error:
            await profile.create_user_profile(
                request,
                UserProfileCreateDto(
                    birth=date(1996, 1, 1),
                    gender="female",
                    weight=60,
                    height=165,
                    allergen_ids=[999],
                ),
                db=db,
            )
        assert (
            db.query(UserProfileEntity)
            .filter(
                UserProfileEntity.account_id == account_without_profile_id
            )
            .count()
            == 0
        )

    assert invalid_allergen_error.value.status_code == 422


@pytest.mark.asyncio
async def test_profile_update_sets_clears_and_preserves_allergen_ids(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="allergen-profile-user")
        allergens_to_add = [
            AllergensEntity(name="milk"),
            AllergensEntity(name="nuts"),
            AllergensEntity(name="soy"),
        ]
        session.add_all([account, *allergens_to_add])
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
            allergens=[allergens_to_add[0]],
        )
        session.add(user_profile)
        session.commit()
        account_id = account.id
        allergen_ids = [allergen.id for allergen in allergens_to_add]

    with api_db_session() as db:
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        await profile.update_user_profile(
            updated_profile=UserProfileUpdateDto(allergen_ids=allergen_ids[1:]),
            user_profile=user_profile,
            db=db,
        )
        current_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        assert {allergen.id for allergen in current_profile.allergens} == set(
            allergen_ids[1:]
        )

        await profile.update_user_profile(
            updated_profile=UserProfileUpdateDto(weight=75),
            user_profile=user_profile,
            db=db,
        )
        result = await profile.update_user_profile(
            updated_profile=UserProfileUpdateDto(age=31),
            user_profile=user_profile,
            db=db,
        )
        assert {allergen.id for allergen in current_profile.allergens} == set(
            allergen_ids[1:]
        )
        assert current_profile.get_age() == 31
        assert result.data.birth == current_profile.birth.date()

        await profile.update_user_profile(
            updated_profile=UserProfileUpdateDto(allergen_ids=[]),
            user_profile=user_profile,
            db=db,
        )
        assert current_profile.allergens == []


@pytest.mark.asyncio
async def test_profile_update_rejects_unknown_allergen_ids(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="invalid-allergen-profile-user")
        session.add(account)
        session.flush()
        user_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=account.id,
        )
        session.add(user_profile)
        session.commit()
        account_id = account.id

    with api_db_session() as db:
        with pytest.raises(HTTPException) as error:
            await profile.update_user_profile(
                updated_profile=UserProfileUpdateDto(allergen_ids=[999]),
                user_profile=db.query(UserProfileEntity)
                .filter(UserProfileEntity.account_id == account_id)
                .one(),
                db=db,
            )

    assert error.value.status_code == 422
    assert error.value.detail == "One or more allergen IDs do not exist"


def test_meal_type_enum_values():
    assert [meal_type.value for meal_type in MealType] == [1, 2, 3]


def test_food_available_time_seeder_assigns_every_food(monkeypatch, api_db_session):
    monkeypatch.setattr(seeds, "SessionLocal", api_db_session)
    expected_times = iter(AvailableTimes)
    monkeypatch.setattr(
        seeds.random,
        "choice",
        lambda available_times: next(expected_times),
    )

    with api_db_session() as session:
        session.add_all(
            FoodEntity(
                name=f"Seeded food {index}",
                carbs=1,
                protein=2,
                fat=3,
                fibre=None,
                high_sugar=False,
                total_calories=4,
                water=5,
                available_time=AvailableTimes.ANYTIME,
                group_id=1,
                type_id=1,
            )
            for index in range(len(AvailableTimes))
        )
        session.commit()

    assert seeds.run_seeding_food_available_times() == len(AvailableTimes)

    with api_db_session() as session:
        seeded_times = [
            food.available_time
            for food in session.query(FoodEntity).order_by(FoodEntity.id).all()
        ]

    assert seeded_times == list(AvailableTimes)


def test_consume_seeder_randomizes_foods_and_is_idempotent(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(seeds, "SessionLocal", session_local)
    sample_call_count = 0

    def sample_foods(population, count):
        nonlocal sample_call_count
        start = sample_call_count
        sample_call_count += 1
        return [
            population[(start + offset) % len(population)]
            for offset in range(count)
        ]

    monkeypatch.setattr(seeds.random, "sample", sample_foods)

    with session_local() as session:
        account = AccountEntity(username="consume-seeder-user", password="test")
        session.add(account)
        session.flush()
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=account.id,
            )
        )
        session.add_all(
            FoodEntity(
                name=f"Food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                fibre=None,
                high_sugar=False,
                total_calories=4,
                water=5,
                available_time=AvailableTimes.ANYTIME,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, seeds.CONSUMES_PER_DATE * 2 + 1)
        )
        session.commit()

    seed_dates = seeds._get_seed_consume_dates(date.today())
    assert seeds.run_seeding_test_consumes() == 31 * seeds.CONSUMES_PER_DATE
    assert seeds.run_seeding_test_consumes() == 0

    with session_local() as session:
        profile = session.query(UserProfileEntity).one()
        consumes = (
            session.query(ConsumeEntity)
            .filter_by(user_id=profile.id)
            .order_by(ConsumeEntity.consumed_at, ConsumeEntity.id)
            .all()
        )
        assert (profile.get_age(), profile.gender, profile.weight) == (30, "male", 70)
        assert len(consumes) == len(seed_dates) * seeds.CONSUMES_PER_DATE
        assert {consume.food_id for consume in consumes} == set(
            range(1, seeds.CONSUMES_PER_DATE * 2 + 1)
        )
        for seed_date in seed_dates:
            daily_consumes = [
                consume
                for consume in consumes
                if consume.consumed_at.date() == seed_date
            ]
            assert len(daily_consumes) == seeds.CONSUMES_PER_DATE
            assert len({consume.food_id for consume in daily_consumes}) == (
                seeds.CONSUMES_PER_DATE
            )
            assert {
                meal_type: sum(
                    consume.meal_type == meal_type for consume in daily_consumes
                )
                for meal_type in seeds.CONSUME_MEAL_TYPES
            } == {
                MealType.BREAKFAST: 4,
                MealType.LUNCH: 3,
                MealType.DINNER: 3,
            }


@pytest.mark.asyncio
async def test_async_error_handler_normalizes_unexpected_errors():
    @utils.async_error_handler
    async def callback():
        raise ValueError("private implementation detail")

    with pytest.raises(HTTPException) as error:
        await callback()

    assert error.value.status_code == 500
    assert error.value.detail == "An unexpected error occurred"