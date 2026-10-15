import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from nutrition_recommendation.service.dto.account import AccountRequestDto
from nutrition_recommendation.service.routes import auth as auth_module
from nutrition_recommendation.storage.db import Base
from nutrition_recommendation.storage.models.account import AccountEntity


@pytest.fixture
def auth_db_session(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(auth_module, "SessionLocal", sessionmaker(bind=engine, autoflush=False, autocommit=False))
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
    yield


@pytest.mark.asyncio
async def test_signup_hashes_password_and_persists_account(auth_db_session):
    result = await auth_module.signUp(AccountRequestDto(username="alice", password="very-secret"))

    assert result["message"] == "User created successfully"
    assert result["user"]["username"] == "alice"

    with auth_module.SessionLocal() as session:
        account = session.query(AccountEntity).filter(AccountEntity.username == "alice").one()
        assert account.username == "alice"
        assert account.password != "very-secret"
        assert auth_module.pwd_context.verify("very-secret", account.password)


@pytest.mark.asyncio
async def test_signin_verifies_password_and_returns_token(auth_db_session):
    await auth_module.signUp(AccountRequestDto(username="bob", password="p@ssword123"))

    result = await auth_module.signIn(AccountRequestDto(username="bob", password="p@ssword123"))

    assert result["token_type"] == "bearer"
    assert result["access_token"]
    assert result["refresh_token"]

    with pytest.raises(HTTPException, match="Invalid username or password"):
        await auth_module.signIn(AccountRequestDto(username="bob", password="wrong-password"))


def test_token_endpoint_is_registered():
    assert any(
        route.path == "/refresh_token" and "POST" in route.methods
        for route in auth_module.router.routes
    )


@pytest.mark.asyncio
async def test_signup_rejects_duplicate_username(auth_db_session):
    account = AccountRequestDto(username="alice", password="very-secret")
    await auth_module.signUp(account)

    with pytest.raises(HTTPException) as error:
        await auth_module.signUp(account)

    assert error.value.status_code == 400
    assert error.value.detail == "Username already registered"


@pytest.mark.asyncio
async def test_refresh_rotates_and_revokes_used_token(auth_db_session):
    await auth_module.signUp(AccountRequestDto(username="carol", password="p@ssword123"))
    signin_result = await auth_module.signIn(
        AccountRequestDto(username="carol", password="p@ssword123")
    )

    refreshed = await auth_module.refresh_access_token(signin_result["refresh_token"])

    assert refreshed["access_token"]
    assert refreshed["refresh_token"] != signin_result["refresh_token"]
    with pytest.raises(HTTPException) as error:
        await auth_module.refresh_access_token(signin_result["refresh_token"])
    assert error.value.status_code == 401

    rotated = await auth_module.refresh_access_token(refreshed["refresh_token"])
    assert rotated["access_token"]
