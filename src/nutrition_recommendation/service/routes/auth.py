import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Body, Depends, HTTPException, status
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from nutrition_recommendation.service.dto import (
    AccountRequestDto,
    AuthTokenResponseDto,
    SignUpResponseDto,
)
from nutrition_recommendation.service.dto.account import (
    AccountSummaryDto,
    AuthTokenDataDto,
    SignUpDataDto,
)
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models import AccountEntity, AccountSessionEntity

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

refresh_token_expiry = timedelta(days=7)
access_token_expiry = timedelta(seconds=180)

token = {
    "refresh_token": {
        "value": os.getenv("REFRESH_TOKEN"),
        "expires_in": refresh_token_expiry,
        "algorithm": "HS256",
    },
    "access_token": {
        "value": os.getenv("ACCESS_TOKEN"),
        "expires_in": access_token_expiry,
        "algorithm": "HS256",
    },
}


def _create_token(
    account_id: int, username: str, token_type: str
) -> tuple[str, datetime]:
    config = token[token_type]
    expires_at = datetime.now(timezone.utc) + config["expires_in"]
    payload = {
        "sub": str(account_id),
        "username": username,
        "token_type": token_type,
        "jti": secrets.token_urlsafe(16),
        "exp": expires_at,
    }
    encoded_token = jwt.encode(
        payload,
        config["value"],
        algorithm=config["algorithm"],
    )
    return encoded_token, expires_at


def _token_fingerprint(refresh_token: str) -> str:
    return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()


def _store_refresh_token(
    session,
    account_id: int,
    refresh_token: str,
    expires_at: datetime,
) -> None:
    session.add(
        AccountSessionEntity(
            account_id=account_id,
            refresh_token_hash=_token_fingerprint(refresh_token),
            expires_at=expires_at.replace(tzinfo=None),
        )
    )


@router.post("/sign_up", response_model=SignUpResponseDto)
@async_error_handler
async def signUp(
    account: AccountRequestDto, db: Session = Depends(get_db)
) -> SignUpResponseDto:
    with db as session:
        existing_account = (
            session.query(AccountEntity)
            .filter(AccountEntity.username == account.username)
            .first()
        )

        if existing_account:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already registered",
            )

        hashed_password = pwd_context.hash(account.password)
        db_account = AccountEntity(username=account.username, password=hashed_password)

        session.add(db_account)
        session.commit()
        session.refresh(db_account)

        return SignUpResponseDto(
            message="User created successfully",
            data=SignUpDataDto(
                user=AccountSummaryDto(id=db_account.id, username=db_account.username)
            ),
        )


@router.post("/refresh_token", response_model=AuthTokenResponseDto)
@async_error_handler
async def refresh_access_token(
    refresh_token: str = Body(..., embed=True),
    db: Session = Depends(get_db),
) -> AuthTokenResponseDto:
    try:
        refresh_config = token["refresh_token"]
        if not refresh_config["value"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Refresh token signing key is not configured",
            )

        payload = jwt.decode(
            refresh_token,
            refresh_config["value"],
            algorithms=[refresh_config["algorithm"]],
        )

        print(f"Decoded refresh token payload: {payload}")
        account_id = payload.get("sub")
        username = payload.get("username")

        if (
            payload.get("token_type") != "refresh_token"
            or not account_id
            or not username
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        access_token_config = token["access_token"]
        if not access_token_config["value"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Access token signing key is not configured",
            )

        try:
            account_id = int(account_id)
        except TypeError, ValueError:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid refresh token",
            )

        with db as session:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            deleted_count = (
                session.query(AccountSessionEntity)
                .filter(
                    AccountSessionEntity.account_id == account_id,
                    AccountSessionEntity.refresh_token_hash
                    == _token_fingerprint(refresh_token),
                    AccountSessionEntity.expires_at > now,
                )
                .delete(synchronize_session=False)
            )
            if deleted_count != 1:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or revoked refresh token",
                )

            encoded_access_token, access_expires_at = _create_token(
                account_id, username, "access_token"
            )
            encoded_refresh_token, refresh_expires_at = _create_token(
                account_id, username, "refresh_token"
            )
            _store_refresh_token(
                session,
                account_id,
                encoded_refresh_token,
                refresh_expires_at,
            )
            session.commit()

        return AuthTokenResponseDto(
            message="Access token refreshed successfully",
            data=AuthTokenDataDto(
                access_token=encoded_access_token,
                token_type="bearer",
                expires_at=access_expires_at.isoformat(),
                refresh_token=encoded_refresh_token,
                refresh_expires_at=refresh_expires_at.isoformat(),
            ),
        )

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )


@router.post("/sign_in", response_model=AuthTokenResponseDto)
@async_error_handler
async def signIn(
    account: AccountRequestDto, db: Session = Depends(get_db)
) -> AuthTokenResponseDto:
    with db as session:
        db_account = (
            session.query(AccountEntity)
            .filter(AccountEntity.username == account.username)
            .first()
        )

        if not db_account or not pwd_context.verify(
            account.password, db_account.password
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
            )

        access_token_config = token["access_token"]
        if not access_token_config["value"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Access token signing key is not configured",
            )

        refresh_token_config = token["refresh_token"]

        if not refresh_token_config["value"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Refresh token signing key is not configured",
            )

        encoded_access_token, access_expires_at = _create_token(
            db_account.id, db_account.username, "access_token"
        )
        encoded_refresh_token, refresh_expires_at = _create_token(
            db_account.id, db_account.username, "refresh_token"
        )
        session.query(AccountSessionEntity).filter_by(account_id=db_account.id).delete(
            synchronize_session=False
        )
        _store_refresh_token(
            session,
            db_account.id,
            encoded_refresh_token,
            refresh_expires_at,
        )
        session.commit()

        return AuthTokenResponseDto(
            message="Signed in successfully",
            data=AuthTokenDataDto(
                access_token=encoded_access_token,
                token_type="bearer",
                expires_at=access_expires_at.isoformat(),
                refresh_token=encoded_refresh_token,
                refresh_expires_at=refresh_expires_at.isoformat(),
            ),
        )
