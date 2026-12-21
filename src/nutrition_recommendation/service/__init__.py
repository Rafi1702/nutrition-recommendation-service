from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.openapi.utils import get_openapi

from nutrition_recommendation.service.dependencies import require_user_profile
from nutrition_recommendation.service.middleware.jwt_auth import JWTAuthMiddleware
from nutrition_recommendation.service.routes import (
    allergens,
    auth,
    consume,
    foods,
    profile,
    recommendations,
)

OPEN_PATHS = ("/docs", "/redoc", "/openapi.json", "/auth")

app = FastAPI(title="Nutrition Recommendation API", version="0.1.0")

app.add_middleware(JWTAuthMiddleware, excluded_paths=OPEN_PATHS)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content={"message": message, "data": None},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"message": "Request validation failed", "data": None},
    )


@app.exception_handler(Exception)
async def unexpected_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"message": "An unexpected error occurred", "data": None},
    )


app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(
    allergens.router,
    prefix="/allergens",
    tags=["Allergens"],
    dependencies=[Depends(require_user_profile)],
)
app.include_router(
    foods.router,
    prefix="/foods",
    tags=["Foods"],
    dependencies=[Depends(require_user_profile)],
)
app.include_router(
    recommendations.router,
    prefix="/foods",
    tags=["Recommendations"],
    dependencies=[Depends(require_user_profile)],
)
app.include_router(
    consume.router,
    prefix="/consume",
    tags=["Consume"],
    dependencies=[Depends(require_user_profile)],
)
app.include_router(profile.router, prefix="/user", tags=["Profile"])
# app.include_router()


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    components = openapi_schema.setdefault("components", {})
    security_schemes = components.setdefault("securitySchemes", {})
    security_schemes["HTTPBearer"] = {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
    }

    for path, path_item in openapi_schema.get("paths", {}).items():
        if path.startswith(OPEN_PATHS):
            continue
        for operation in path_item.values():
            if isinstance(operation, dict):
                operation["security"] = [{"HTTPBearer": []}]

    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi

# def main() -> None:
#     import uvicorn

#     uvicorn.run("nutrition_recommendation.service:app", host="0.0.0.0", port=8000, reload=True)


__all__ = ["app", "main"]
