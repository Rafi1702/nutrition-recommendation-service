from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from nutrition_recommendation.service.dto.account import AccountRequestDto
from nutrition_recommendation.service import app
from nutrition_recommendation.service.routes import auth as auth_module
from nutrition_recommendation.service.middleware import jwt_auth
from nutrition_recommendation.storage.db import Base, get_db
from nutrition_recommendation.storage.models.account import AccountEntity
from nutrition_recommendation.storage.models.account_session import AccountSessionEntity
from nutrition_recommendation.storage.models import (
    ConsumeEntity,
    FoodEntity,
    MealType,
    UserProfileEntity,
)


@pytest.fixture
def auth_db_session(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setitem(app.dependency_overrides, get_db, override_get_db)
    monkeypatch.setitem(
        auth_module.token["access_token"],
        "value",
        "test-access-secret-that-is-at-least-32-bytes",
    )
    monkeypatch.setitem(
        auth_module.token["refresh_token"],
        "value",
        "test-refresh-secret-that-is-at-least-32-bytes",
    )
    monkeypatch.setattr(jwt_auth, "SessionLocal", session_local, raising=False)
    yield session_local


@pytest.mark.asyncio
async def test_signup_hashes_password_and_persists_account(auth_db_session):
    result = await auth_module.signUp(AccountRequestDto(username="alice", password="very-secret"), db=auth_db_session())

    assert result.message == "User created successfully"
    assert result.data.user.username == "alice"

    with auth_db_session() as session:
        account = session.query(AccountEntity).filter(AccountEntity.username == "alice").one()
        assert account.username == "alice"
        assert account.password != "very-secret"
        assert auth_module.pwd_context.verify("very-secret", account.password)


@pytest.mark.asyncio
async def test_signin_verifies_password_and_returns_token(auth_db_session):
    await auth_module.signUp(AccountRequestDto(username="bob", password="p@ssword123"), db=auth_db_session())

    result = await auth_module.signIn(AccountRequestDto(username="bob", password="p@ssword123"), db=auth_db_session())

    assert result.message == "Signed in successfully"
    assert result.data.token_type == "bearer"
    assert result.data.access_token
    assert result.data.refresh_token

    with pytest.raises(HTTPException, match="Invalid username or password"):
        await auth_module.signIn(AccountRequestDto(username="bob", password="wrong-password"), db=auth_db_session())


@pytest.mark.asyncio
async def test_refresh_token_expires_seven_days_after_signin(auth_db_session):
    credentials = AccountRequestDto(
        username="seven-day-refresh-user",
        password="seven-day-refresh-password",
    )
    await auth_module.signUp(credentials, db=auth_db_session())

    issued_at = datetime.now(UTC)
    result = await auth_module.signIn(credentials, db=auth_db_session())
    expires_at = datetime.fromisoformat(result.data.refresh_expires_at)

    assert timedelta(days=7) <= expires_at - issued_at < timedelta(days=7, seconds=5)


@pytest.mark.asyncio
async def test_signin_replaces_existing_refresh_session_and_signup_creates_none(auth_db_session):
    credentials = AccountRequestDto(username="session-user", password="p@ssword123")
    await auth_module.signUp(credentials, db=auth_db_session())

    with auth_db_session() as session:
        assert session.query(AccountSessionEntity).count() == 0

    first_signin = await auth_module.signIn(credentials, db=auth_db_session())
    second_signin = await auth_module.signIn(credentials, db=auth_db_session())

    with auth_db_session() as session:
        sessions = session.query(AccountSessionEntity).all()
        assert len(sessions) == 1
        assert sessions[0].refresh_token_hash == auth_module._token_fingerprint(
            second_signin.data.refresh_token
        )

    with pytest.raises(HTTPException, match="Invalid or revoked refresh token"):
        await auth_module.refresh_access_token(
            first_signin.data.refresh_token, db=auth_db_session()
        )


def test_token_endpoint_is_registered():
    assert any(
        route.path == "/refresh_token" and "POST" in route.methods
        for route in auth_module.router.routes
    )


@pytest.mark.asyncio
async def test_signup_rejects_duplicate_username(auth_db_session):
    account = AccountRequestDto(username="alice", password="very-secret")
    await auth_module.signUp(account, db=auth_db_session())

    with pytest.raises(HTTPException) as error:
        await auth_module.signUp(account, db=auth_db_session())

    assert error.value.status_code == 400
    assert error.value.detail == "Username already registered"


@pytest.mark.asyncio
async def test_refresh_rotates_and_revokes_used_token(auth_db_session):
    await auth_module.signUp(AccountRequestDto(username="carol", password="p@ssword123"), db=auth_db_session())
    signin_result = await auth_module.signIn(
        AccountRequestDto(username="carol", password="p@ssword123"), db=auth_db_session()
    )

    refreshed = await auth_module.refresh_access_token(
        signin_result.data.refresh_token, db=auth_db_session()
    )
    assert refreshed.data.access_token
    assert refreshed.data.refresh_token != signin_result.data.refresh_token
    with pytest.raises(HTTPException) as error:
        await auth_module.refresh_access_token(
            signin_result.data.refresh_token, db=auth_db_session()
        )
    assert error.value.status_code == 401

    rotated = await auth_module.refresh_access_token(
        refreshed.data.refresh_token, db=auth_db_session()
    )
    assert rotated.data.access_token


@pytest.mark.asyncio
async def test_refresh_endpoint_accepts_refresh_token_in_json_body(auth_db_session):
    credentials = AccountRequestDto(username="body-refresh-user", password="p@ssword123")
    await auth_module.signUp(credentials, db=auth_db_session())
    signin_result = await auth_module.signIn(credentials, db=auth_db_session())

    with TestClient(app) as client:
        response = client.post(
            "/auth/refresh_token",
            json={"refresh_token": signin_result.data.refresh_token},
        )

    assert response.status_code == 200
    assert response.json()["message"] == "Access token refreshed successfully"
    assert response.json()["data"]["access_token"]
    assert response.json()["data"]["refresh_token"] != signin_result.data.refresh_token


def test_auth_http_errors_use_standard_response_shape(auth_db_session):
    with TestClient(app) as client:
        response = client.post(
            "/auth/sign_in",
            json={"username": "missing", "password": "invalid"},
        )

    assert response.status_code == 401
    assert response.json() == {
        "message": "Invalid username or password",
        "data": None,
    }


def test_auth_validation_errors_use_standard_response_shape(auth_db_session):
    with TestClient(app) as client:
        response = client.post("/auth/refresh_token", json={})

    assert response.status_code == 422
    assert response.json() == {
        "message": "Request validation failed",
        "data": None,
    }


def test_auth_middleware_errors_use_standard_response_shape():
    with TestClient(app) as client:
        response = client.get("/foods")

    assert response.status_code == 401
    assert response.json() == {"message": "Not authenticated", "data": None}


@pytest.mark.asyncio
async def test_expired_access_token_does_not_revoke_refresh_session(
    auth_db_session, monkeypatch
):
    credentials = AccountRequestDto(
        username="expired-access-user", password="test-password"
    )
    signup = await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", auth_module.token["access_token"]["value"])
    expired_access_token = jwt.encode(
        {
            "sub": str(signup.data.user.id),
            "token_type": "access_token",
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        },
        auth_module.token["access_token"]["value"],
        algorithm="HS256",
    )

    with TestClient(app) as client:
        response = client.get(
            "/foods/recommendations",
            headers={"Authorization": f"Bearer {expired_access_token}"},
        )
        refresh_response = client.post(
            "/auth/refresh_token",
            json={"refresh_token": signin.data.refresh_token},
        )

    assert response.status_code == 401
    assert refresh_response.status_code == 200
    assert refresh_response.json()["data"]["access_token"]
    assert (
        refresh_response.json()["data"]["refresh_token"]
        != signin.data.refresh_token
    )


@pytest.mark.asyncio
async def test_protected_route_401_does_not_revoke_refresh_session(
    auth_db_session, monkeypatch
):
    credentials = AccountRequestDto(
        username="unauthorized-access-user", password="test-password"
    )
    await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", auth_module.token["access_token"]["value"])

    unauthorized_app = FastAPI()
    unauthorized_app.add_middleware(jwt_auth.JWTAuthMiddleware)

    @unauthorized_app.get("/protected")
    async def unauthorized_endpoint():
        raise HTTPException(status_code=401, detail="Unauthorized")

    with TestClient(unauthorized_app) as client:
        response = client.get(
            "/protected",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )

    assert response.status_code == 401
    refreshed = await auth_module.refresh_access_token(
        signin.data.refresh_token, db=auth_db_session()
    )
    assert refreshed.data.refresh_token != signin.data.refresh_token


@pytest.mark.asyncio
async def test_foods_endpoint_uses_standard_response_shape(auth_db_session, monkeypatch):
    credentials = AccountRequestDto(username="foods-user", password="test-password")
    signup = await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", "test-access-secret-that-is-at-least-32-bytes")
    with auth_db_session() as session:
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=signup.data.user.id,
            )
        )
        session.commit()

    with TestClient(app) as client:
        response = client.get(
            "/foods?cursor=0&limit=10",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )

    assert response.status_code == 200
    assert response.history == []
    assert response.json()["message"] == "Foods retrieved successfully"
    assert set(response.json()) == {"message", "data"}
    assert set(response.json()["data"]) == {"items", "next_cursor", "has_more"}


@pytest.mark.asyncio
async def test_profile_is_required_for_protected_routes_but_can_be_created(
    auth_db_session, monkeypatch
):
    credentials = AccountRequestDto(
        username="profile-required-user", password="test-password"
    )
    signup = await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", "test-access-secret-that-is-at-least-32-bytes")
    headers = {"Authorization": f"Bearer {signin.data.access_token}"}

    with TestClient(app) as client:
        blocked_response = client.get("/foods", headers=headers)
        daily_consumption_response = client.get(
            "/user/profile/daily-total-consumption", headers=headers
        )
        profile_update_response = client.put(
            "/user/profile", headers=headers, json={"weight": 75}
        )
        profile_response = client.get("/user/profile", headers=headers)
        create_response = client.post(
            "/user/profile",
            headers=headers,
            json={
                "birth": "1996-01-01",
                "gender": "male",
                "weight": 70,
                "height": 175,
            },
        )
        foods_response = client.get("/foods", headers=headers)
        daily_consumption_after_create = client.get(
            "/user/profile/daily-total-consumption", headers=headers
        )

    assert blocked_response.status_code == 404
    assert blocked_response.json() == {
        "message": "User profile not found",
        "data": None,
    }
    assert daily_consumption_response.status_code == 404
    assert profile_update_response.status_code == 404
    assert profile_response.status_code == 200
    assert profile_response.json()["data"] is None
    assert create_response.status_code == 201
    assert create_response.json()["data"]["user_id"] == signup.data.user.id
    assert foods_response.status_code == 200
    assert daily_consumption_after_create.status_code == 200


@pytest.mark.asyncio
async def test_consume_endpoint_accepts_meals_and_returns_grouped_logs(
    auth_db_session, monkeypatch
):
    credentials = AccountRequestDto(
        username="consume-endpoint-user", password="test-password"
    )
    signup = await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", "test-access-secret-that-is-at-least-32-bytes")

    with auth_db_session() as session:
        session.add(
            UserProfileEntity(
                birth=datetime(1996, 1, 1),
                gender="male",
                weight=70,
                height=175,
                account_id=signup.data.user.id,
            )
        )
        food = FoodEntity(
            name="Test food",
            carbs=1,
            protein=2,
            fat=3,
            total_calories=4,
            water=5,
            group_id=1,
            type_id=1,
        )
        session.add(food)
        session.commit()
        food_id = food.id

    with TestClient(app) as client:
        response = client.post(
            "/consume/",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
            json={
                "meals": [{"meal_type": 1, "food_ids": [food_id]}],
                "portion_g": 150,
                "consumed_at": "2026-01-15",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Consumption logs updated successfully."
    assert len(body["data"]["items"]) == 1
    assert body["data"]["items"][0]["meal_type"] == "breakfast"
    assert body["data"]["items"][0]["consumes"][0]["food"]["id"] == food_id
    assert body["data"]["items"][0]["consumes"][0]["portion_g"] == 150


@pytest.mark.asyncio
async def test_consume_logs_filter_by_consumed_at_query_date(
    auth_db_session, monkeypatch
):
    credentials = AccountRequestDto(
        username="consume-logs-date-user", password="test-password"
    )
    signup = await auth_module.signUp(credentials, db=auth_db_session())
    signin = await auth_module.signIn(credentials, db=auth_db_session())
    monkeypatch.setenv("ACCESS_TOKEN", "test-access-secret-that-is-at-least-32-bytes")

    with auth_db_session() as session:
        profile = UserProfileEntity(
            birth=datetime(1996, 1, 1),
            gender="male",
            weight=70,
            height=175,
            account_id=signup.data.user.id,
        )
        session.add(profile)
        foods = [
            FoodEntity(
                name=f"Date-filtered food {food_id}",
                carbs=1,
                protein=2,
                fat=3,
                total_calories=4,
                water=5,
                group_id=1,
                type_id=1,
            )
            for food_id in range(1, 5)
        ]
        session.add_all(foods)
        session.flush()
        expected_food_ids = [foods[1].id, foods[0].id]
        session.add_all(
            [
                ConsumeEntity(
                    user_id=profile.id,
                    food_id=foods[0].id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 11, 20, 0, 1, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=profile.id,
                    food_id=foods[1].id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 11, 20, 23, 59, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=profile.id,
                    food_id=foods[2].id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 11, 19, 23, 59, tzinfo=UTC),
                ),
                ConsumeEntity(
                    user_id=profile.id,
                    food_id=foods[3].id,
                    meal_type=MealType.BREAKFAST,
                    consumed_at=datetime(2026, 11, 21, 0, 0, tzinfo=UTC),
                ),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        response = client.get(
            "/consume/me?limit=3&meal_type=1&consumed_at=2026-11-20",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        empty_response = client.get(
            "/consume/me?limit=3&meal_type=1&consumed_at=2026-11-22",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        range_response = client.get(
            "/consume/me?limit=3&meal_type=1&start_date=2026-11-20&end_date=2026-11-21",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        grouped_response = client.get(
            "/consume/me?group_by=consumed_at&consumed_at=2026-11-20",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        grouped_page_response = client.get(
            "/consume/me?group_by=consumed_at&start_date=2026-11-20&end_date=2026-11-21&limit=1",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        grouped_next_page_response = client.get(
            "/consume/me",
            params={
                "group_by": "consumed_at",
                "start_date": "2026-11-20",
                "end_date": "2026-11-21",
                "limit": 1,
                "cursor": "261120",
            },
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        first_page_response = client.get(
            "/consume/me?limit=1&meal_type=1&consumed_at=2026-11-20",
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )
        next_cursor = first_page_response.json()["data"]["next_cursor"]
        second_page_response = client.get(
            "/consume/me",
            params={
                "limit": 1,
                "meal_type": 1,
                "consumed_at": "2026-11-20",
                "cursor": next_cursor,
            },
            headers={"Authorization": f"Bearer {signin.data.access_token}"},
        )

    assert response.status_code == 200, response.text
    consumes = response.json()["data"]["items"][0]["consumes"]
    assert [consume["food"]["id"] for consume in consumes] == expected_food_ids
    assert {consume["consumed_at"] for consume in consumes} == {"2026-11-20"}
    assert empty_response.status_code == 200, empty_response.text
    assert empty_response.json()["data"]["items"] == []
    assert range_response.status_code == 200, range_response.text
    range_consumes = range_response.json()["data"]["items"][0]["consumes"]
    assert [consume["food"]["id"] for consume in range_consumes] == [
        4,
        *expected_food_ids,
    ]
    assert grouped_response.status_code == 200, grouped_response.text
    grouped_item = grouped_response.json()["data"]["items"][0]
    assert grouped_item["consumed_at"] == "2026-11-20"
    assert {
        consume["consumed_at"] for consume in grouped_item["consumes"]
    } == {"2026-11-20"}
    assert [
        consume["meal_type"] for consume in grouped_item["consumes"]
    ] == ["breakfast", "breakfast"]
    assert [
        consume["food"]["id"] for consume in grouped_item["consumes"]
    ] == expected_food_ids
    assert grouped_page_response.status_code == 200, grouped_page_response.text
    grouped_page = grouped_page_response.json()["data"]
    assert grouped_page["items"][0]["consumed_at"] == "2026-11-21"
    assert grouped_page["next_cursor"] == "261120"
    assert grouped_page["has_more"] is True
    assert grouped_next_page_response.status_code == 200, grouped_next_page_response.text
    grouped_next_page = grouped_next_page_response.json()["data"]
    assert grouped_next_page["items"][0]["consumed_at"] == "2026-11-20"
    assert [
        consume["food"]["id"]
        for consume in grouped_next_page["items"][0]["consumes"]
    ] == expected_food_ids
    assert grouped_next_page["next_cursor"] is None
    assert first_page_response.status_code == 200, first_page_response.text
    assert isinstance(next_cursor, str)
    assert second_page_response.status_code == 200, second_page_response.text
    assert [
        consume["food"]["id"]
        for group in second_page_response.json()["data"]["items"]
        for consume in group["consumes"]
    ] == [expected_food_ids[1]]
