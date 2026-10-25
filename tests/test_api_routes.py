from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.consume import (
    ConsumeRequestDto,
)
from nutrition_recommendation.service.routes import consume, foods, profile
from nutrition_recommendation.service import utils
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models import (
    AccountEntity,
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
            ConsumeRequestDto(user_id=1, food_id=3, meal_type=MealType.BREAKFAST),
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
            age=30,
            gender="male",
            weight=70,
            account_id=current_account.id,
        )
        other_profile = UserProfileEntity(
            age=30,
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
        assert (profile.age, profile.gender, profile.weight) == (30, "male", 70)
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