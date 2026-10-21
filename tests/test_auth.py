import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from nutrition_recommendation.service.dto.account import AccountRequestDto
from nutrition_recommendation.service import app
from nutrition_recommendation.service.routes import auth as auth_module
from nutrition_recommendation.storage.db import Base, get_db
from nutrition_recommendation.storage.models.account import AccountEntity
from nutrition_recommendation.storage.models.user_session import UserSessionEntity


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
    yield session_local


@pytest.mark.asyncio
async def test_signup_hashes_password_and_persists_account(auth_db_session):
    result = await auth_module.signUp(AccountRequestDto(username="alice", password="very-secret"), db=auth_db_session())

    assert result["message"] == "User created successfully"
    assert result["user"]["username"] == "alice"

    with auth_db_session() as session:
        account = session.query(AccountEntity).filter(AccountEntity.username == "alice").one()
        assert account.username == "alice"
        assert account.password != "very-secret"
        assert auth_module.pwd_context.verify("very-secret", account.password)


@pytest.mark.asyncio
async def test_signin_verifies_password_and_returns_token(auth_db_session):
    await auth_module.signUp(AccountRequestDto(username="bob", password="p@ssword123"), db=auth_db_session())

    result = await auth_module.signIn(AccountRequestDto(username="bob", password="p@ssword123"), db=auth_db_session())

    assert result["token_type"] == "bearer"
    assert result["access_token"]
    assert result["refresh_token"]

    with pytest.raises(HTTPException, match="Invalid username or password"):
        await auth_module.signIn(AccountRequestDto(username="bob", password="wrong-password"), db=auth_db_session())


@pytest.mark.asyncio
async def test_signin_replaces_existing_refresh_session_and_signup_creates_none(auth_db_session):
    credentials = AccountRequestDto(username="session-user", password="p@ssword123")
    await auth_module.signUp(credentials, db=auth_db_session())

    with auth_db_session() as session:
        assert session.query(UserSessionEntity).count() == 0

    first_signin = await auth_module.signIn(credentials, db=auth_db_session())
    second_signin = await auth_module.signIn(credentials, db=auth_db_session())

    with auth_db_session() as session:
        sessions = session.query(UserSessionEntity).all()
        assert len(sessions) == 1
        assert sessions[0].refresh_token_hash == auth_module._token_fingerprint(
            second_signin["refresh_token"]
        )

    with pytest.raises(HTTPException, match="Invalid or revoked refresh token"):
        await auth_module.refresh_access_token(first_signin["refresh_token"], db=auth_db_session())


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

    refreshed = await auth_module.refresh_access_token(signin_result["refresh_token"], db=auth_db_session())
    assert refreshed["access_token"]
    assert refreshed["refresh_token"] != signin_result["refresh_token"]
    with pytest.raises(HTTPException) as error:
        await auth_module.refresh_access_token(signin_result["refresh_token"], db=auth_db_session())
    assert error.value.status_code == 401

    rotated = await auth_module.refresh_access_token(refreshed["refresh_token"], db=auth_db_session())
    assert rotated["access_token"]


@pytest.mark.asyncio
async def test_refresh_endpoint_accepts_refresh_token_in_json_body(auth_db_session):
    credentials = AccountRequestDto(username="body-refresh-user", password="p@ssword123")
    await auth_module.signUp(credentials, db=auth_db_session())
    signin_result = await auth_module.signIn(credentials, db=auth_db_session())

    with TestClient(app) as client:
        response = client.post(
            "/auth/refresh_token",
            json={"refresh_token": signin_result["refresh_token"]},
        )

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert response.json()["refresh_token"] != signin_result["refresh_token"]
