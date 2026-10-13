import os

import jwt
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response


class JWTAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if path == "/auth" or path.startswith("/auth/"):
            return await call_next(request)

        authorization = request.headers.get("Authorization", "")
        scheme, _, access_token = authorization.partition(" ")

        print(f"Authorization header: {authorization}")
        if scheme.lower() != "bearer" or not access_token:
            return JSONResponse(
                status_code=401,
                content={"detail": "Not authenticated"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        secret = os.getenv("ACCESS_TOKEN")
        if not secret:
            return JSONResponse(
                status_code=500,
                content={"detail": "Access token signing key is not configured"},
            )

        try:
            payload = jwt.decode(access_token, secret, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or expired access token"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid access token subject"},
                headers={"WWW-Authenticate": "Bearer"},
            )

        request.state.user_id = subject
        return await call_next(request)