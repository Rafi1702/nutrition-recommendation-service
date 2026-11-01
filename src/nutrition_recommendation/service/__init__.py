from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from nutrition_recommendation.service.middleware.jwt_auth import JWTAuthMiddleware
from nutrition_recommendation.service.routes import (
    allergens,
    auth,
    consume,
    foods,
    profile,
    recommendations,
)

app = FastAPI(title="Nutrition Recommendation API", version="0.1.0")
app.add_middleware(JWTAuthMiddleware)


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
async def unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"message": "An unexpected error occurred", "data": None},
    )


app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(allergens.router, prefix="/allergens", tags=["Allergens"])
app.include_router(foods.router, prefix="/foods", tags=["Foods"])
app.include_router(
    recommendations.router,
    prefix="/foods",
    tags=["Recommendations"],
)
app.include_router(consume.router, prefix="/consume", tags=["Consume"])
app.include_router(profile.router, prefix="/user", tags=["Profile"])


def main() -> None:
    import uvicorn

    uvicorn.run("nutrition_recommendation.service:app", host="0.0.0.0", port=8000, reload=True)


__all__ = ["app", "main"]

# import numpy as np
# import pandas as pd
# from scipy.optimize import linprog

# NUTRIENT_COLUMNS = ["carbs", "protein", "fat", "water", "total_calories"]


# def _prepare_food_frame(food_df: pd.DataFrame) -> pd.DataFrame:
#     df = food_df.copy()
#     missing = [column for column in ["name", *NUTRIENT_COLUMNS] if column not in df.columns]
#     if missing:
#         raise ValueError(f"Food dataframe is missing required columns: {missing}")

#     for column in NUTRIENT_COLUMNS:
#         df[column] = pd.to_numeric(df[column], errors="coerce")

#     df = df.dropna(subset=NUTRIENT_COLUMNS).reset_index(drop=True)
#     if df.empty:
#         raise ValueError("No valid food rows available for recommendation.")

#     return df


# def find_similar_foods(
#     food_df: pd.DataFrame,
#     target_nutrients: dict[str, float],
#     top_k: int = 10,
# ) -> pd.DataFrame:
#     """Return the most similar foods to the target nutrient profile using cosine similarity."""
#     df = _prepare_food_frame(food_df)
#     if top_k <= 0:
#         raise ValueError("top_k must be positive")

#     target_vector = np.array(
#         [float(target_nutrients.get(column, 0.0)) for column in NUTRIENT_COLUMNS],
#         dtype=float,
#     )
#     target_norm = np.linalg.norm(target_vector)
#     if target_norm == 0:
#         return df.head(top_k).copy()

#     food_matrix = df[NUTRIENT_COLUMNS].to_numpy(dtype=float)
#     food_norms = np.linalg.norm(food_matrix, axis=1)
#     food_norms[food_norms == 0] = 1.0

#     similarities = (food_matrix @ target_vector) / (food_norms * target_norm)
#     df["similarity"] = similarities
#     return df.sort_values("similarity", ascending=False).head(top_k).reset_index(drop=True)


# def calculate_food_portions(
#     food_df: pd.DataFrame,
#     target_nutrients: dict[str, float],
#     max_total_weight: float = 1000.0,
# ) -> pd.DataFrame:
#     """Compute the minimal-weight food mix that meets the requested nutrient target."""
#     df = _prepare_food_frame(food_df)
#     target_nutrients = {key: float(value) for key, value in target_nutrients.items()}
#     if not target_nutrients:
#         raise ValueError("target_nutrients cannot be empty")

#     nutrient_names = [column for column in NUTRIENT_COLUMNS if column in target_nutrients]
#     if not nutrient_names:
#         raise ValueError("No supported nutrient names were provided in target_nutrients")

#     matrix = []
#     rhs = []
#     for nutrient_name in nutrient_names:
#         matrix.append(-(df[nutrient_name].to_numpy(dtype=float) / 100.0))
#         rhs.append(-float(target_nutrients[nutrient_name]))

#     a_ub = np.vstack(matrix)
#     b_ub = np.array(rhs, dtype=float)
#     c = np.ones(len(df), dtype=float)
#     bounds = [(0.0, max_total_weight) for _ in range(len(df))]

#     result = linprog(c=c, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")
#     if not result.success:
#         raise ValueError(f"No feasible portion combination found: {result.message}")

#     df["portion_g"] = result.x
#     solution = df.loc[df["portion_g"] > 1e-6, ["name", "portion_g"]].copy()
#     solution["portion_g"] = solution["portion_g"].round(2)
#     return solution.reset_index(drop=True)


# def recommend_food_portions(
#     target_nutrients: dict[str, float],
#     top_k: int = 10,
#     max_total_weight: float = 1000.0,
# ) -> pd.DataFrame:
#     """Find the closest foods by cosine similarity, then solve the best combination of portions."""
#     from nutrition_recommendation.storage.db import SessionLocal
#     from nutrition_recommendation.storage.models.food import FoodEntity

#     with SessionLocal() as session:
#         rows = session.query(FoodEntity).all()

#     data = []
#     for row in rows:
#         data.append(
#             {
#                 "name": row.name,
#                 "carbs": float(row.carbs),
#                 "protein": float(row.protein),
#                 "fat": float(row.fat),
#                 "water": float(row.water),
#                 "total_calories": float(row.total_calories),
#             }
#         )

#     if not data:
#         raise ValueError("No foods found in the database for recommendation.")

#     all_foods = pd.DataFrame(data)
#     similar = find_similar_foods(all_foods, target_nutrients, top_k=top_k)
#     return calculate_food_portions(similar, target_nutrients, max_total_weight=max_total_weight)


# if __name__ == "__main__":
#     sample_target = {
#         "carbs": 100.0,
#         "protein": 60.0,
#         "fat": 35.0,
#         "water": 1000.0,
#         "total_calories": 1800.0,
#     }
#     print(recommend_food_portions(sample_target, top_k=10))