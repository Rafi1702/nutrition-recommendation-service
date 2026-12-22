# Nutrition Recommendation API — Key Features

A FastAPI backend that calculates daily calorie and macronutrient targets from a user's profile, tracks meal consumption across dates and portions, filters foods by expanded allergen keywords, and recommends foods for each meal based on remaining nutrient needs.

---

## Feature Overview

| Area | Key Capability | Primary Endpoints |
| --- | --- | --- |
| **Authentication** | Bcrypt passwords, short-lived JWT access tokens, single-session refresh-token rotation | `POST /auth/sign_up`, `POST /auth/sign_in`, `POST /auth/refresh_token` |
| **User Profile & Targets** | Profile CRUD with automatic BMI, BMR (Harris-Benedict), TDEE, and per-meal calorie splits | `GET /user/profile`, `POST /user/profile`, `PUT /user/profile`, `GET /user/profile/daily-total-consumption` |
| **Recommendations** | Remaining-macro calculation, allergen keyword filtering, composite macro + meal-time ranking | `GET /foods/recommendations` |
| **Consumption Logging** | Portion-aware meal logging, flexible meal/date grouping, inclusive date ranges, atomic batch delete | `POST /consume`, `GET /consume`, `GET /consume/me`, `GET /consume/filter`, `DELETE /consume/me` |
| **Pagination** | Cursor-based pagination (`limit + 1` lookahead) with integer ID, composite opaque, and date-group cursors | `GET /consume/me`, `GET /consume/filter`, `GET /allergens`, `GET /foods/` |
| **Analytics** | Monthly nutrient totals, zero-filled daily breakdown, and logging consistency percentage | `GET /consume/analytics/monthly` |
| **Allergens & Foods** | Allergen catalog (paginated & full) and food catalog with nutrition per 100 g | `GET /allergens`, `GET /allergens/all`, `GET /foods/` |
| **API Infrastructure** | Unified `{message, data}` envelope, global error handlers, OpenAPI Bearer auth | All routes |
| **Data & Tooling** | SQLAlchemy 2.0 + Alembic migrations, Panganku Selenium scraper, CPU worker pool | Internal modules |

---

## 1. Authentication & Single-Session JWT Management

- **Password Security**: Passwords are hashed and verified with `bcrypt` via `passlib`.
- **Dual-Token JWT (`HS256`)**:
  - **Access token**: short-lived (**180 seconds**), sent via `Authorization: Bearer <access_token>`.
  - **Refresh token**: long-lived (**7 days**), signed with a separate secret and carrying a unique `jti`.
- **One Active Session per Account**: Refresh tokens are stored as **SHA-256 hashes** in `account_session` with a unique constraint on `account_id`. Signing in removes any existing session for that account.
- **Single-Use Refresh Rotation**: `POST /auth/refresh_token` atomically deletes the presented refresh token hash (requiring it to exist and be unexpired) and issues a fresh access/refresh token pair.
- **Middleware Enforcement**: `JWTAuthMiddleware` protects all routes except `/docs`, `/redoc`, `/openapi.json`, and `/auth`. Beyond signature/expiry validation, it verifies the account still has an active, unexpired session row in the database so revoked sessions fail immediately with `401`.
- **Profile Guard**: Resource routers (`/allergens`, `/foods`, `/consume`) depend on `require_user_profile`, returning `404` if the authenticated account has not created a profile yet.

---

## 2. User Profile & Nutritional Target Calculation

`GET /user/profile`, `POST /user/profile`, and `PUT /user/profile` manage each account's biometric profile (`birth`, `gender`, `weight` in kg, `height` in cm, `activity`, and `allergen_ids`). On update, `age` can be passed to derive `birth`.

- **Validation**: Enforces one profile per account (`409 Conflict` on duplicate create), non-future birth dates, positive weight/height/age, valid `gender` (`male`, `female`) and `activity` enum values, and existing allergen IDs (`422` if any ID is invalid).
- **Automatic Calculations**:
  - **BMI**: `weight / (height / 100)²` (rounded to 2 decimal places).
  - **BMR**: Revised Harris-Benedict equation:
    - Male: `88.362 + 13.397 × weight + 4.799 × height - 5.677 × age`
    - Female: `447.593 + 9.247 × weight + 3.098 × height - 4.330 × age`
  - **TDEE**: `BMR × activity multiplier`:
    - `sedentary`: `1.2`
    - `light`: `1.375`
    - `moderate`: `1.55`
    - `very_active`: `1.725`
    - `extra_active`: `1.9`
  - **Daily Meal Calorie Distribution**: `25%` breakfast, `35%` lunch, `40%` dinner.
- **Meal Calorie Totals**: `GET /user/profile/daily-total-consumption` returns summed calories grouped by `breakfast_total`, `lunch_total`, and `dinner_total` across the user's logged consumption records (without a date filter).

---

## 3. Personalized Food Recommendations

`GET /foods/recommendations` returns ranked food suggestions for `breakfast`, `lunch`, and `dinner` tailored to the authenticated user's remaining nutrient needs for today (UTC).

### How It Works

1. **Macro Targets**: Converts each meal's calorie target into gram targets using a default calorie split of **50% carbohydrates (4 kcal/g), 20% protein (4 kcal/g), and 30% fat (9 kcal/g)** *(general defaults, not medical or clinical advice)*.
2. **Subtract Today's Intake**: Queries today's (UTC) consumption logs for each meal, scales food nutrition values (stored per **100 g**) by `portion_g / 100`, and clamps remaining targets at `0` so over-consumed macros do not become negative.
3. **Allergen Keyword Filtering**: Uses `PersonalizedFoodRulesEngine` to expand each of the user's selected allergens with related keywords from the `allergens_keywords` table. It performs a case-insensitive substring match against each food's `name`, `group.name`, and `type.name`. *(Best-effort filter — it does not inspect ingredient lists or cross-contamination.)*
4. **Composite Scoring & Ranking**: Evaluates every candidate food with `total_calories > 0` and non-negative macro values using a weighted score:
   - **80% Macro Cosine Similarity** (`0` to `1`): cosine similarity between the food's `(carbs, protein, fat)` vector and the meal's remaining target macro vector.
   - **20% Meal-Time Availability Score**: `1.0` when `available_time` matches the meal (`morning` → breakfast, `afternoon` → lunch, `evening` → dinner), `0.5` for `anytime`, and `0.0` otherwise.
   - Sorted by `recommendation_score` descending, then `macro_similarity` descending, then `group_id` ascending.
5. **Response Shape**: Returns up to `limit` items per meal (default `5`, maximum `5`) grouped into `breakfast`, `lunch`, and `dinner` arrays, with each item containing `meal_type`, `food`, and `similarity_score` (rounded to 4 decimals). No pagination is applied.
   - Returns empty meal lists when no foods pass allergen filtering or when a meal's remaining macros are all zero.
   - Returns `404` if the user has no profile and `422` if height/target calories are missing or non-positive.

---

## 4. Consumption Logging, Filtering & Grouping

### Logging Meals (`POST /consume`)

- Accepts `meals` (non-empty list of `{meal_type, food_ids}` with no duplicate `meal_type` entries), optional `portion_g` (default `100.0`, must be `> 0`), and optional `consumed_at` (`YYYY-MM-DD`, defaults to the current UTC date and is stored at midnight UTC).
- Validates that every referenced food ID exists (`404` with the missing IDs otherwise).
- Deduplicates `food_ids` within each meal, inserts the new `ConsumeEntity` rows, and returns the user's logs for the submitted meal types and date grouped by `meal_type`.

Example payload:

```json
{
  "meals": [
    { "meal_type": 1, "food_ids": [1, 2] },
    { "meal_type": 2, "food_ids": [3] }
  ],
  "portion_g": 150,
  "consumed_at": "2026-11-21"
}
```

### Querying Personal Logs (`GET /consume/me`)

Resolves the profile for the authenticated account and returns only that user's logs, supporting two grouping modes and flexible date filtering:

- **Meal-Type Grouping (default, no `group_by`)**:
  - `meal_type` is **required** (accepts `BREAKFAST`, `LUNCH`, `DINNER`, case-insensitive, or `1`, `2`, `3`).
  - Returns `items` grouped by `meal_type`, each containing a `consumes` list with `id`, `food`, `portion_g`, and `consumed_at` (`YYYY-MM-DD` or `null`).
- **Date Grouping (`group_by=consumed_at`)**:
  - `meal_type` is **optional** — omit it to include all meals, or pass it to filter within each date group.
  - Returns `items` grouped by UTC date (`consumed_at` as `YYYY-MM-DD` or `null`), where each consume entry also includes its own `meal_type`.
- **Date Filtering**:
  - Exact single UTC date: `consumed_at=YYYY-MM-DD`.
  - Inclusive UTC range: `start_date=YYYY-MM-DD` and/or `end_date=YYYY-MM-DD` (either bound may be omitted).
  - Validation (`422`): `consumed_at` cannot be combined with `start_date` or `end_date`, and `start_date` must be on or before `end_date`.

### Atomic Batch Deletion (`DELETE /consume/me`)

- Accepts `{"ids": [1, 2]}` (single ID uses a one-item list; duplicate IDs are deduplicated).
- Works cleanly with either `GET /consume/me` grouping mode since every consume entry exposes its `id`.
- Checks that every requested ID exists and belongs to the authenticated user; if any ID is missing, returns `404` and deletes none.

### Additional Read Endpoints

- `GET /consume`: Returns consumption logs (optional `mealtype` filter) grouped by `meal_type`.
- `GET /consume/filter`: Returns cursor-paginated consumption logs filtered by a required `meal_type`.

---

## 5. Cursor Pagination

Paginated endpoints avoid offset drift and skip extra `COUNT(*)` queries by fetching `limit + 1` records, returning the first `limit` items, and setting:

- `has_more`: `true` if more than `limit` records matched; otherwise `false`.
- `next_cursor`: token to pass back for the next page, or `null` when `has_more` is `false`.
- `limit`: default `20`, minimum `1`, maximum `100`.

The API uses **three distinct cursor strategies** tailored to each endpoint:

| Strategy | Endpoints | Ordering | Cursor Format | Behavior |
| --- | --- | --- | --- | --- |
| **Integer ID Cursor** | `GET /allergens`, `GET /foods/`, `GET /consume/filter` | `id ASC` | Positive integer (`ge=0`) | Fetches rows where `id > cursor`. |
| **Opaque Composite Cursor** | `GET /consume/me` (ungrouped) | `consumed_at DESC NULLS LAST, id DESC` | URL-safe base64 JSON (unpadded): `{"consumed_at": "<ISO-8601 UTC \| null>", "id": <int>}` | Uses `id` to break timestamp ties and cleanly pages through historical rows with `consumed_at = null`. Invalid tokens return `422`. |
| **Date-Group Cursor** | `GET /consume/me?group_by=consumed_at` | `DATE(consumed_at) DESC NULLS LAST` | `YYMMDD` string (e.g., `"261120"`) | Paginates **whole UTC calendar-day groups**. `next_cursor` is the calendar day *before* the last returned group and is applied **inclusively** (`DATE(consumed_at) <= cursor` or `null`). Invalid formats return `422`. |

### Ungrouped Pagination Example (`GET /consume/me`)

```http
GET /consume/me?meal_type=breakfast&start_date=2026-11-20&end_date=2026-11-23&limit=2 HTTP/1.1
Authorization: Bearer <access_token>
```

```json
{
  "message": "Consumption logs retrieved successfully",
  "data": {
    "items": [
      {
        "meal_type": "breakfast",
        "consumes": [
          {
            "id": 101,
            "food": {
              "id": 12,
              "name": "Oatmeal",
              "carbs": 12.5,
              "protein": 3.2,
              "fat": 1.8,
              "high_sugar": false,
              "total_calories": 80,
              "water": 10.1,
              "group_id": 1,
              "type_id": 1
            },
            "portion_g": 100.0,
            "consumed_at": "2026-11-20"
          }
        ]
      }
    ],
    "next_cursor": "<opaque base64url cursor>",
    "has_more": true
  }
}
```

Pass the returned `next_cursor` back unchanged along with the same filters and `limit`.

### Grouped Pagination Example (`GET /consume/me?group_by=consumed_at`)

```http
GET /consume/me?group_by=consumed_at&start_date=2026-11-20&end_date=2026-11-21&limit=1 HTTP/1.1
Authorization: Bearer <access_token>
```

```json
{
  "message": "Consumption logs retrieved successfully",
  "data": {
    "items": [
      {
        "consumed_at": "2026-11-21",
        "consumes": [
          {
            "id": 101,
            "meal_type": "breakfast",
            "food": {
              "id": 12,
              "name": "Oatmeal",
              "carbs": 12.5,
              "protein": 3.2,
              "fat": 1.8,
              "high_sugar": false,
              "total_calories": 80,
              "water": 10.1,
              "group_id": 1,
              "type_id": 1
            },
            "portion_g": 100.0,
            "consumed_at": "2026-11-21"
          }
        ]
      }
    ],
    "next_cursor": "261120",
    "has_more": true
  }
}
```

Request the next day group by passing `cursor=261120` with a date range (rather than an exact `consumed_at` filter):

```http
GET /consume/me?group_by=consumed_at&start_date=2026-11-20&end_date=2026-11-21&limit=1&cursor=261120 HTTP/1.1
Authorization: Bearer <access_token>
```

When no records match the filters, `items` is `[]`, `next_cursor` is `null`, and `has_more` is `false`.

---

## 6. Monthly Nutrition Analytics

`GET /consume/analytics/monthly?year=2026&month=11` returns aggregated intake and daily tracking history for the authenticated user.

- **Portion Scaling**: Sums `carbs`, `protein`, `fat`, `fibre` (coalescing `null` to `0`), `total_calories`, and `water`, each scaled by `portion_g / 100.0` and rounded to 2 decimal places.
- **Complete Daily Breakdown**: Returns an entry in `daily_intake` for **every calendar day** in the requested month, setting `consumed: false` and zero-filled nutrients on unlogged days.
- **Consistency Metric**:
  - `days_in_month`: total days in the month (handles leap years via `calendar.monthrange`).
  - `days_logged`: count of distinct dates with at least one consume record.
  - `consistency_percentage`: `round(days_logged / days_in_month * 100, 2)` — measures **logging consistency**, not whether calorie or macro targets were met.

---

## 7. Allergens & Food Catalog

- **Allergens**:
  - `GET /allergens`: Returns allergens ordered by `id` with integer ID cursor pagination (`cursor`, `limit`).
  - `GET /allergens/all`: Returns the complete allergen list without pagination.
- **Foods**:
  - `GET /foods/`: Returns foods ordered by `id` with integer ID cursor pagination (`cursor`, `limit`). *(Currently marked `include_in_schema=False`.)*
  - Each food stores nutritional values per **100 g** (`carbs`, `protein`, `fat`, `fibre`, `total_calories`, `water`), a `high_sugar` flag, a meal `available_time` (`morning`, `afternoon`, `evening`, `anytime`), plus `group_id` and `type_id` foreign keys.

---

## 8. Standardized Response Envelope & Error Handling

- **Consistent Envelope**: Endpoints return `{ "message": "<string>", "data": <payload | null> }` via the generic `ResponseDto[T]`.
- **Global Exception Handlers**:
  - `StarletteHTTPException` → matching HTTP status with `{ "message": <detail>, "data": null }`.
  - `RequestValidationError` → `422` with `{ "message": "Request validation failed", "data": null }`.
  - Unhandled `Exception` → `500` with `{ "message": "An unexpected error occurred", "data": null }`.
- **OpenAPI Security**: Custom OpenAPI schema attaches `HTTPBearer` JWT security automatically to all non-excluded endpoints.

---

## 9. Data Layer, Migrations & Ingestion Tooling

- **Database & Migrations**: SQLAlchemy 2.0 ORM backed by SQLite (`app.db`) with versioned Alembic migrations covering accounts, single-session refresh tokens, user profiles (height, birth date, activity, allergens), allergens and allergen keywords, foods (water, fibre, high sugar, available time), and consumption logs (meal types, portions, UTC timestamps).
- **Web Scraper** (`src/nutrition_recommendation/scrapper/web_scrapper.py`): Selenium-based scraper targeting [panganku.org](https://www.panganku.org/id-ID/semua_nutrisi) with transactional, duplicate-safe food insertion and fibre updates.
- **CPU-Bound Worker Helper** (`src/nutrition_recommendation/service/worker.py`): Provides `run_cpu_bound` backed by a `ProcessPoolExecutor` to offload picklable CPU-intensive work from the async event loop.

> **Note**: Additional route modules (`health_problems.py` and `image.py` for ImageKit upload auth) exist in `src/nutrition_recommendation/service/routes/` but are not currently mounted on the FastAPI app.
