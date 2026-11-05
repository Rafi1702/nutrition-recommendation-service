import os
from datetime import UTC, datetime

import jwt
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models.account_session import AccountSessionEntity


def _account_id_from_payload(payload: dict) -> int | None:
    if payload.get("token_type") != "access_token":
        return None

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.isdecimal():
        return None

    account_id = int(subject)
    return account_id if account_id > 0 else None


def _revoke_account_session(account_id: int) -> None:
    with SessionLocal() as session:
        (
            session.query(AccountSessionEntity)
            .filter(AccountSessionEntity.account_id == account_id)
            .delete(synchronize_session=False)
        )
        session.commit()


class JWTAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        EXCLUDED_PATHS = ("/docs", "/redoc", "/openapi.json", "/auth")
        if path in EXCLUDED_PATHS or path.startswith(EXCLUDED_PATHS):
            return await call_next(request)
        authorization = request.headers.get("Authorization", "")
        scheme, _, access_token = authorization.partition(" ")

        if scheme.lower() != "bearer" or not access_token:
            return JSONResponse(
                status_code=401,
                content={"message": "Not authenticated", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )

        secret = os.getenv("ACCESS_TOKEN")
        if not secret:
            return JSONResponse(
                status_code=500,
                content={
                    "message": "Access token signing key is not configured",
                    "data": None,
                },
            )

        try:
            payload = jwt.decode(access_token, secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            try:
                expired_payload = jwt.decode(
                    access_token,
                    secret,
                    algorithms=["HS256"],
                    options={"verify_exp": False},
                )
            except jwt.InvalidTokenError:
                expired_payload = {}
            account_id = _account_id_from_payload(expired_payload)
            if account_id is not None:
                _revoke_account_session(account_id)
            return JSONResponse(
                status_code=401,
                content={"message": "Invalid or expired access token", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )
        except jwt.InvalidTokenError:
            return JSONResponse(
                status_code=401,
                content={"message": "Invalid or expired access token", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )

        account_id = _account_id_from_payload(payload)
        if account_id is None:
            return JSONResponse(
                status_code=401,
                content={"message": "Invalid access token subject", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )

        now = datetime.now(UTC).replace(tzinfo=None)
        with SessionLocal() as session:
            account_session = (
                session.query(AccountSessionEntity)
                .filter(AccountSessionEntity.account_id == account_id)
                .first()
            )
            if account_session is None or account_session.expires_at <= now:
                session.query(AccountSessionEntity).filter(
                    AccountSessionEntity.account_id == account_id
                ).delete(synchronize_session=False)
                session.commit()
                return JSONResponse(
                    status_code=401,
                    content={"message": "Invalid or revoked access token", "data": None},
                    headers={"WWW-Authenticate": "Bearer"},
                )

        request.state.user_id = str(account_id)
        response = await call_next(request)
        if response.status_code == 401:
            _revoke_account_session(account_id)
        return response