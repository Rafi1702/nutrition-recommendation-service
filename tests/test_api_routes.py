import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.consume import (
    ConsumeFilterRequestDto,
    ConsumeRequestDto,
)
from nutrition_recommendation.service.routes import consume, foods
from nutrition_recommendation.service import utils
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models import ConsumeEntity, FoodEntity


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
            [
                ConsumeEntity(user_id=1, food_id=1, eat_time="2026-09-29T08:00:00Z"),
                ConsumeEntity(user_id=1, food_id=2, eat_time="2026-09-29T12:00:00Z"),
            ]
        )
        session.commit()

    result = await consume.consume_foods(
        ConsumeRequestDto(user_id=1, food_id=3, eat_time="2026-09-29T08:00:00Z")
    )
    logs = await consume.get_consume_logs()
    filtered = await consume.filter_consume_logs(
        ConsumeFilterRequestDto(eat_time="2026-09-29T08:00:00Z")
    )

    assert result["data"]["food_id"] == 3
    assert len(logs) == 3
    assert [log["food_id"] for log in filtered] == [1, 3]


@pytest.mark.asyncio
async def test_async_error_handler_normalizes_unexpected_errors():
    @utils.async_error_handler
    async def callback():
        raise ValueError("private implementation detail")

    with pytest.raises(HTTPException) as error:
        await callback()

    assert error.value.status_code == 500
    assert error.value.detail == "An unexpected error occurred"