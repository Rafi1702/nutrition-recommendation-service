from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.consume import (
    ConsumeRequestDto,
)
from nutrition_recommendation.service.routes import consume, foods
from nutrition_recommendation.service import utils
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models import AccountEntity, ConsumeEntity, FoodEntity
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.seeders import seeds


@pytest.fixture
def api_db_session(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(foods, "SessionLocal", session_local)
    monkeypatch.setattr(consume, "SessionLocal", session_local)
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

    first_page = await foods.get_foods(cursor=None, limit=2)
    second_page = await foods.get_foods(cursor=first_page["next_cursor"], limit=2)

    assert [food["id"] for food in first_page["items"]] == [1, 2]
    assert first_page["has_more"] is True
    assert [food["id"] for food in second_page["items"]] == [3, 4]
    assert second_page["has_more"] is False
    assert second_page["next_cursor"] is None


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
                ConsumeEntity(user_id=1, food_id=1, eat_time="2026-09-29T08:00:00Z"),
                ConsumeEntity(user_id=1, food_id=4, eat_time="2026-09-29T10:30:00Z"),
                ConsumeEntity(user_id=1, food_id=2, eat_time="2026-09-29T12:00:00Z"),
                ConsumeEntity(user_id=1, food_id=5, eat_time="2026-09-30T08:00:00Z"),
            ]
        )
        session.commit()

    result = await consume.consume_foods(
        ConsumeRequestDto(user_id=1, food_id=3, eat_time="2026-09-29T10:00:00+02:00")
    )
    request = SimpleNamespace(state=SimpleNamespace(user_id="1"))
    first_page = await consume.get_consume_logs(request, cursor=None, limit=2)
    second_page = await consume.get_consume_logs(
        request, cursor=first_page["next_cursor"], limit=2
    )
    filtered_first_page = await consume.filter_consume_logs(
        eat_time="2026-09-29T08:30:00+00:00", cursor=None, limit=2
    )
    filtered_second_page = await consume.filter_consume_logs(
        eat_time="2026-09-29T08:30:00+00:00",
        cursor=filtered_first_page["next_cursor"],
        limit=2,
    )

    assert result["data"]["food"] == {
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
    assert result["data"]["eat_time"] == "2026-09-29T08:00:00Z"
    assert result["data"]["meal_type"] == "breakfast"
    assert [log["id"] for log in first_page["items"]] == [1, 2]
    assert first_page["has_more"] is True
    assert [log["id"] for log in second_page["items"]] == [3, 4]
    assert second_page["has_more"] is True
    assert second_page["next_cursor"] == 4
    assert [log["food"]["id"] for log in filtered_first_page["items"]] == [1, 4]
    assert filtered_first_page["has_more"] is True
    assert [log["food"]["id"] for log in filtered_second_page["items"]] == [3]
    assert filtered_second_page["has_more"] is False
    assert filtered_second_page["next_cursor"] is None
    assert all(
        log["meal_type"] == "breakfast"
        for log in filtered_first_page["items"] + filtered_second_page["items"]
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
                ConsumeEntity(user_id=1, food_id=1, eat_time="2026-09-29T08:00:00Z"),
                ConsumeEntity(user_id=2, food_id=2, eat_time="2026-09-29T09:00:00Z"),
                ConsumeEntity(user_id=1, food_id=3, eat_time="2026-09-29T10:00:00Z"),
            ]
        )
        session.commit()

    request = SimpleNamespace(state=SimpleNamespace(user_id="1"))
    first_page = await consume.get_consume_logs(request, cursor=None, limit=1)
    second_page = await consume.get_consume_logs(
        request, cursor=first_page["next_cursor"], limit=1
    )

    assert [log["user_id"] for log in first_page["items"]] == [1]
    assert first_page["has_more"] is True
    assert [log["user_id"] for log in second_page["items"]] == [1]
    assert second_page["has_more"] is False


@pytest.mark.asyncio
async def test_consume_endpoints_reject_timezone_naive_timestamps(api_db_session):
    with pytest.raises(HTTPException) as create_error:
        await consume.consume_foods(
            ConsumeRequestDto(user_id=1, food_id=3, eat_time="2026-09-29T08:00:00")
        )

    with pytest.raises(HTTPException) as filter_error:
        await consume.filter_consume_logs(
            eat_time="2026-09-29T08:00:00"
        )

    assert create_error.value.status_code == 422
    assert filter_error.value.status_code == 422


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
                eat_time="2026-10-18T08:00:00Z",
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
            eat_time: sum(consume.eat_time[11:19] == eat_time for consume in consumes)
            for eat_time in seeds.CONSUME_MEAL_TIMES
        } == {"08:00:00": 10, "12:00:00": 10, "18:00:00": 10}


@pytest.mark.asyncio
async def test_async_error_handler_normalizes_unexpected_errors():
    @utils.async_error_handler
    async def callback():
        raise ValueError("private implementation detail")

    with pytest.raises(HTTPException) as error:
        await callback()

    assert error.value.status_code == 500
    assert error.value.detail == "An unexpected error occurred"