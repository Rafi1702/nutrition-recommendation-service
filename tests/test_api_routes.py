from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.consume import (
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
from nutrition_recommendation.service.routes.food_rules import (
    find_best_portions,
)
from nutrition_recommendation.service import utils
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models import (
    AccountEntity,
    AllergensEntity,
    ConsumeEntity,
    FoodEntity,
    MealType,
)
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.seeders import seeds


@pytest.fixture
def api_db_session(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    yield session_local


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


@pytest.mark.asyncio
async def test_foods_use_id_cursor_pagination(api_db_session):
    with api_db_session() as session:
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
        session.commit()

    with api_db_session() as db:
        first_page = await foods.get_foods(db=db, cursor=None, limit=2)
        second_page = await foods.get_foods(
            db=db, cursor=first_page.data.next_cursor, limit=2
        )

    assert [food.id for food in first_page.data.items] == [1, 2]
    assert first_page.data.has_more is True
    assert [food.id for food in second_page.data.items] == [3, 4]
    assert second_page.data.has_more is False
    assert second_page.data.next_cursor is None


@pytest.mark.asyncio
async def test_food_recommendations_use_current_profile_needs_per_meal(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="recommendation-user")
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
        session.add_all(
            [
                FoodEntity(
                    name="Macro match",
                    carbs=15,
                    protein=6,
                    fat=4,
                    fibre=2,
                    total_calories=120,
                    water=5,
                    group_id=1,
                    type_id=1,
                ),
                *[
                    FoodEntity(
                        name=f"Food {calories}",
                        carbs=1,
                        protein=2,
                        fat=3,
                        total_calories=calories,
                        water=5,
                        group_id=1,
                        type_id=1,
                    )
                    for calories in (100, 200, 300, 400, 500)
                ],
            ]
        )
        session.commit()
        account_id = account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        result = await recommendations.recommend_foods(
            request=request, db=db, cursor=None, limit=20
        )
        user_profile = (
            db.query(UserProfileEntity)
            .filter(UserProfileEntity.account_id == account_id)
            .one()
        )
        expected_needs = user_profile.get_daily_calorie_distribution()

    assert result.message == "Food recommendations retrieved successfully"
    assert result.data.user_id == account_id
    assert [meal.meal_type for meal in result.data.items] == [
        "breakfast",
        "lunch",
        "dinner",
    ]
    for meal in result.data.items:
        assert meal.target_calories == expected_needs[meal.meal_type]
        assert meal.target_macros.carbs == round(meal.target_calories * 0.5 / 4, 2)
        assert meal.target_macros.protein == round(meal.target_calories * 0.2 / 4, 2)
        assert meal.target_macros.fat == round(meal.target_calories * 0.3 / 9, 2)
        assert 0 < len(meal.recommended_foods) <= 5
        assert all(recommendation.portion_g > 0 for recommendation in meal.recommended_foods)
        assert [
            recommendation.similarity_score
            for recommendation in meal.recommended_foods
        ] == sorted(
            (
                recommendation.similarity_score
                for recommendation in meal.recommended_foods
            ),
            reverse=True,
        )
        assert sum(
            recommendation.nutrients.carbs
            for recommendation in meal.recommended_foods
        ) == pytest.approx(meal.target_macros.carbs, abs=0.1)
        assert sum(
            recommendation.nutrients.protein
            for recommendation in meal.recommended_foods
        ) == pytest.approx(meal.target_macros.protein, abs=0.1)
        assert sum(
            recommendation.nutrients.fat
            for recommendation in meal.recommended_foods
        ) == pytest.approx(meal.target_macros.fat, abs=0.1)
        matching_food = next(
            recommendation
            for recommendation in meal.recommended_foods
            if recommendation.food.name == "Macro match"
        )
        assert matching_food.similarity_score == 1
        assert matching_food.nutrients.fibre is not None
        assert matching_food.nutrients.carbs == round(
            15 * matching_food.portion_g / 100, 2
        )
        assert matching_food.nutrients.fibre == round(
            2 * matching_food.portion_g / 100, 2
        )
        assert matching_food.nutrients.water == round(
            5 * matching_food.portion_g / 100, 2
        )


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

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        result = await recommendations.recommend_foods(
            request=request, db=db, cursor=None, limit=20
        )

    assert result.message == "Food recommendations retrieved successfully"
    assert result.data.user_id == account_id
    assert result.data.items == []
    assert result.data.next_cursor is None
    assert result.data.has_more is False


@pytest.mark.asyncio
async def test_food_recommendations_paginate_and_filter_food_names_by_allergen(
    api_db_session,
):
    with api_db_session() as session:
        account = AccountEntity(username="paginated-recommendation-user")
        milk = AllergensEntity(name="milk")
        session.add_all([account, milk])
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
                FoodEntity(
                    name="Milk shake",
                    carbs=12,
                    protein=8,
                    fat=4,
                    total_calories=120,
                    water=5,
                    group_id=1,
                    type_id=1,
                ),
                FoodEntity(
                    name="Rice",
                    carbs=28,
                    protein=3,
                    fat=1,
                    total_calories=130,
                    water=5,
                    group_id=1,
                    type_id=1,
                ),
                FoodEntity(
                    name="Chicken",
                    carbs=0,
                    protein=31,
                    fat=4,
                    total_calories=165,
                    water=5,
                    group_id=1,
                    type_id=1,
                ),
                FoodEntity(
                    name="Milk powder",
                    carbs=10,
                    protein=25,
                    fat=26,
                    total_calories=400,
                    water=5,
                    group_id=1,
                    type_id=1,
                ),
            ]
        )
        session.commit()
        account_id = account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        first_page = await recommendations.recommend_foods(
            request=request, db=db, cursor=None, limit=2
        )
        second_page = await recommendations.recommend_foods(
            request=request,
            db=db,
            cursor=first_page.data.next_cursor,
            limit=2,
        )

    assert first_page.data.next_cursor == 2
    assert first_page.data.has_more is True
    assert {
        recommendation.food.name
        for meal in first_page.data.items
        for recommendation in meal.recommended_foods
    } <= {"Rice"}

    assert second_page.data.next_cursor is None
    assert second_page.data.has_more is False
    assert {
        recommendation.food.name
        for meal in second_page.data.items
        for recommendation in meal.recommended_foods
    } <= {"Chicken"}


@pytest.mark.asyncio
async def test_food_recommendations_subtract_todays_consumed_portion(api_db_session):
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
            total_calories=165,
            water=0,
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

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        result = await recommendations.recommend_foods(
            request=request, db=db, cursor=None, limit=20
        )
        user_profile = db.query(UserProfileEntity).filter_by(id=profile_id).one()
        breakfast = next(
            meal for meal in result.data.items if meal.meal_type == "breakfast"
        )
        breakfast_target = user_profile.get_daily_calorie_distribution()["breakfast"]

    assert breakfast.target_calories == breakfast_target - 82.5
    assert breakfast.target_macros.carbs == pytest.approx(
        round(breakfast_target * 0.5 / 4 - 10, 2)
    )
    assert breakfast.target_macros.protein == pytest.approx(
        round(breakfast_target * 0.2 / 4 - 5, 2)
    )
    assert breakfast.target_macros.fat == pytest.approx(
        round(breakfast_target * 0.3 / 9 - 2.5, 2)
    )


def test_recommender_scales_portion_to_profile_meal_need_and_ranks_by_cosine():
    user_profile = UserProfileEntity(
        birth=datetime(1996, 1, 1),
        gender="male",
        weight=70,
        height=175,
        account_id=1,
    )
    matching_food = FoodEntity(
        id=1,
        name="Macro match",
        carbs=15,
        protein=6,
        fat=4,
        total_calories=120,
        water=5,
        group_id=1,
        type_id=1,
    )
    other_food = FoodEntity(
        id=2,
        name="Different macros",
        carbs=1,
        protein=2,
        fat=3,
        total_calories=120,
        water=5,
        group_id=1,
        type_id=1,
    )

    result = find_best_portions(
        foods=[other_food, matching_food],
        user_profile=user_profile,
        meal_type="breakfast",
    )
    expected_calories = user_profile.get_daily_calorie_distribution()["breakfast"]

    assert result.target_calories == expected_calories
    assert result.recommendations[0].food.id == matching_food.id
    assert result.recommendations[0].similarity_score == pytest.approx(1.0)
    assert result.recommendations[0].portion_g == pytest.approx(
        expected_calories * 100 / matching_food.total_calories
    )


@pytest.mark.asyncio
async def test_food_recommendations_require_profile_height(api_db_session):
    with api_db_session() as session:
        account = AccountEntity(username="incomplete-recommendation-user")
        session.add(account)
        session.flush()
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=None,
                account_id=account.id,
            )
        )
        session.commit()
        account_id = account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db, pytest.raises(HTTPException) as error:
        await recommendations.recommend_foods(
            request=request, db=db, cursor=None, limit=20
        )

    assert error.value.status_code == 422
    assert error.value.detail == "Height is required to calculate food recommendations"


@pytest.mark.asyncio
async def test_consume_logs_can_be_created_listed_and_filtered(api_db_session):
    with api_db_session() as session:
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
                ConsumeEntity(user_id=1, food_id=1, meal_type=MealType.BREAKFAST),
                ConsumeEntity(user_id=1, food_id=4, meal_type=MealType.BREAKFAST),
                ConsumeEntity(user_id=1, food_id=2, meal_type=MealType.LUNCH),
                ConsumeEntity(user_id=1, food_id=5, meal_type=MealType.BREAKFAST),
            ]
        )
        session.commit()

    with api_db_session() as db:
        result = await consume.consume_foods(
            ConsumeRequestDto(
                user_id=1,
                food_id=3,
                meal_type=MealType.BREAKFAST,
                portion_g=250,
            ),
            db=db,
        )
        logs = await consume.get_consume_logs(db=db, mealtype=None)
        breakfast_logs = await consume.get_consume_logs(
            db=db, mealtype=MealType.BREAKFAST
        )
        filtered_first_page = await consume.filter_consume_logs(
            db=db, meal_type=MealType.BREAKFAST, cursor=None, limit=2
        )
        filtered_second_page = await consume.filter_consume_logs(
            db=db,
            meal_type=MealType.BREAKFAST,
            cursor=filtered_first_page.data.next_cursor,
            limit=2,
        )

    assert result.data.food.model_dump(mode="json") == {
        "id": 3,
        "name": "Food 3",
        "carbs": 1,
        "protein": 2,
        "fat": 3,
        "total_calories": 4,
        "water": 5,
        "group_id": 1,
        "type_id": 1,
    }
    assert result.data.meal_type == MealType.BREAKFAST
    assert result.data.portion_g == 250
    assert result.data.consumed_at is not None
    assert [log.id for log in logs.data.items] == [1, 2, 3, 4, 5]
    assert [log.id for log in breakfast_logs.data.items] == [1, 2, 4, 5]
    assert not hasattr(logs.data, "next_cursor")
    assert not hasattr(logs.data, "has_more")
    assert [log.food.id for log in filtered_first_page.data.items] == [1, 4]
    assert filtered_first_page.data.has_more is True
    assert [log.food.id for log in filtered_second_page.data.items] == [5, 3]
    assert filtered_second_page.data.has_more is False
    assert filtered_second_page.data.next_cursor is None
    assert all(
        log.meal_type == MealType.BREAKFAST
        for log in filtered_first_page.data.items
        + filtered_second_page.data.items
    )


@pytest.mark.asyncio
async def test_consume_logs_only_return_authenticated_users_records(api_db_session):
    with api_db_session() as session:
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
            for food_id in range(1, 4)
        )
        session.flush()
        session.add_all(
            [
                ConsumeEntity(user_id=1, food_id=1, meal_type=MealType.BREAKFAST),
                ConsumeEntity(user_id=2, food_id=2, meal_type=MealType.BREAKFAST),
                ConsumeEntity(user_id=1, food_id=3, meal_type=MealType.BREAKFAST),
            ]
        )
        session.commit()

    request = SimpleNamespace(state=SimpleNamespace(user_id="1"))
    with api_db_session() as db:
        all_logs = await consume.get_consume_logs(db=db)
        filtered_logs = await consume.filter_consume_logs(
            db=db, meal_type=MealType.BREAKFAST, cursor=None, limit=20
        )
        current_user_logs = await consume.get_user_consume_logs(request, db=db)

    assert [log.user_id for log in all_logs.data.items] == [1, 2, 1]
    assert [log.user_id for log in filtered_logs.data.items] == [1, 2, 1]
    assert [log.user_id for log in current_user_logs.data.items] == [1, 1]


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
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="female",
            weight=60,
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

    request = SimpleNamespace(
        state=SimpleNamespace(user_id=str(current_account_id))
    )
    with api_db_session() as db:
        result = await profile.get_daily_total_consumption(request, db=db)

    assert result.message == "Daily consumption retrieved successfully"
    assert result.data.user_id == current_account_id
    assert result.data.breakfast_total == 100
    assert result.data.lunch_total == 250
    assert result.data.dinner_total == 0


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
            account_id=account.id,
            allergens=[allergens_to_add[0]],
        )
        session.add(user_profile)
        session.commit()
        account_id = account.id
        allergen_ids = [allergen.id for allergen in allergens_to_add]

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        await profile.update_user_profile(
            request,
            UserProfileUpdateDto(allergen_ids=allergen_ids[1:]),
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
            request,
            UserProfileUpdateDto(weight=75),
            db=db,
        )
        result = await profile.update_user_profile(
            request,
            UserProfileUpdateDto(age=31),
            db=db,
        )
        assert {allergen.id for allergen in current_profile.allergens} == set(
            allergen_ids[1:]
        )
        assert current_profile.get_age() == 31
        assert result.data.birth == current_profile.birth.date()

        await profile.update_user_profile(
            request,
            UserProfileUpdateDto(allergen_ids=[]),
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
            account_id=account.id,
        )
        session.add(user_profile)
        session.commit()
        account_id = account.id

    request = SimpleNamespace(state=SimpleNamespace(user_id=str(account_id)))
    with api_db_session() as db:
        with pytest.raises(HTTPException) as error:
            await profile.update_user_profile(
                request,
                UserProfileUpdateDto(allergen_ids=[999]),
                db=db,
            )

    assert error.value.status_code == 422
    assert error.value.detail == "One or more allergen IDs do not exist"


def test_meal_type_enum_values():
    assert [meal_type.value for meal_type in MealType] == [1, 2, 3]


def test_consume_seeder_keeps_ten_foods_per_meal_time(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(seeds, "SessionLocal", session_local)

    with session_local() as session:
        session.add(AccountEntity(username="tes1", password="test"))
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
            for food_id in range(1, 31)
        )
        session.commit()

    assert seeds.run_seeding_test_consumes() == 30

    with session_local() as session:
        profile = session.query(UserProfileEntity).one()
        session.add(
            ConsumeEntity(
                user_id=profile.id,
                food_id=1,
                meal_type=MealType.BREAKFAST,
            )
        )
        session.commit()

    assert seeds.run_seeding_test_consumes() == 30
    assert seeds.run_seeding_test_consumes() == 0

    with session_local() as session:
        profile = session.query(UserProfileEntity).one()
        consumes = session.query(ConsumeEntity).order_by(ConsumeEntity.food_id).all()
        assert (profile.get_age(), profile.gender, profile.weight) == (30, "male", 70)
        assert len(consumes) == 30
        assert [consume.food_id for consume in consumes] == list(range(1, 31))
        assert {
            meal_type: sum(consume.meal_type == meal_type for consume in consumes)
            for meal_type in seeds.CONSUME_MEAL_TYPES
        } == {
            MealType.BREAKFAST: 10,
            MealType.LUNCH: 10,
            MealType.DINNER: 10,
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