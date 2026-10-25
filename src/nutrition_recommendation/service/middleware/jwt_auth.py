import os

import jwt
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response


class JWTAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        EXCLUDED_PATHS = ("/docs", "/redoc", "/openapi.json", "/auth")
        if path in EXCLUDED_PATHS or path.startswith(EXCLUDED_PATHS):
            return await call_next(request)

        authorization = request.headers.get("Authorization", "")
        scheme, _, access_token = authorization.partition(" ")

        print(f"Authorization header: {authorization}")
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
        except jwt.InvalidTokenError:
            return JSONResponse(
                status_code=401,
                content={"message": "Invalid or expired access token", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )

        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject:
            return JSONResponse(
                status_code=401,
                content={"message": "Invalid access token subject", "data": None},
                headers={"WWW-Authenticate": "Bearer"},
            )

        request.state.user_id = subject
        return await call_next(request)