# Food recommendations

`GET /foods/recommendations` returns food options for the authenticated user's
remaining breakfast, lunch, and dinner nutrient needs. It subtracts today's
(UTC) logged consumption for each meal, ranks foods by cosine similarity between
their carbohydrate, protein, and fat profiles and the remaining macronutrient
target, then uses bounded least squares to find portions for the ten highest
matches. It returns up to ten food recommendations per meal as a flat `items`
list; each item identifies its `meal_type` and includes the recommended portion
in grams, estimated calories, quantified nutrients, and a cosine similarity
score from 0 to 1.
Food nutrition values are treated as values per 100 g. Targets use a 50%
carbohydrate, 20% protein, and 30% fat calorie split; these are general
defaults, not medical or individualized clinical advice.

Recommendations accept ID-cursor pagination with `cursor` (exclusive, optional)
and `limit` (default 20, maximum 100). The response data retains `user_id` and
returns paginated `items` with `next_cursor` and `has_more`. Each meal is scored
against its own remaining macronutrient target after subtracting today's
consumption for that meal. The cursor and `limit` page the eligible food pool
used to create those recommendations. When no foods are available after
allergen filtering, `items` is an empty list. Each page is selected from foods
with positive calorie values before allergen filtering; the current allergen
rule checks the food name only, so it is a best-effort filter rather than a
reliable check of ingredients or cross-contamination.

Consumption records accept an optional `portion_g` (default 100 g) and record
their creation time in UTC. Historical records are migrated with a 100 g
portion, but their date remains unknown, so they are not subtracted from
today's nutrient remainder.

`POST /consume/` accepts `meals`, a list of objects containing a `meal_type` and
its `food_ids` list; for example, `{"meals":[{"meal_type":1,"food_ids":[1,2]},
{"meal_type":2,"food_ids":[3]}]}` (`1` is breakfast and `2` is lunch). Each submitted meal
replaces that user's logs for the meal and UTC consumption date, preserving
logs for other meals and dates. An empty `food_ids` list clears that meal's logs
for the selected date. The optional `consumed_at` date string (`YYYY-MM-DD`)
defaults to the current UTC date and selects the date to update. Logged rows use
midnight UTC for that date. The optional `portion_g` applies to every submitted
food and defaults to 100 g. Consume-log responses group records under `items`
by `meal_type`; each group contains a `consumes` list, for example:
`{"items":[{"meal_type":"breakfast","consumes":[{"id":1,"food":{...}}]}]}`.
`GET /consume/me` requires a `meal_type` query parameter (`BREAKFAST`, `LUNCH`,
`DINNER`, or `1`, `2`, `3`) unless `group_by=consumed_at` is set. In grouped
mode, `meal_type` is optional and filters the included meals when provided;
otherwise all meal types are included. Results are grouped by UTC date into
items with a `consumed_at` key formatted as `YYMMDD` and a `consumes` list;
each consume contains its own `meal_type`, food, portion, and timestamp.
Without `group_by`, the existing meal-type grouping is returned. Both modes
support an opaque `cursor` token and `limit` (default 20, maximum 100).
Ungrouped pages are ordered by `consumed_at` descending, with the consume ID
breaking timestamp ties; grouped pages paginate whole date groups. The optional
`consumed_at` query parameter filters logs to one UTC date in `YYYY-MM-DD`
format. Alternatively, `start_date` and `end_date` define an inclusive UTC date
range; either bound may be omitted, but `consumed_at` cannot be combined with
either range parameter. The route resolves the profile belonging to the
authenticated account and returns only that profile's logs for the requested
meal and date range.

`GET /consume/analytics/monthly?year=2026&month=11` returns monthly nutrient
totals and a daily breakdown for the authenticated user. Nutrients are scaled
by each logged portion, and every calendar day is included with zero values
when no consumption was logged. `days_logged` counts dates with at least one
consume record; `consistency_percentage` is `days_logged / days_in_month * 100`.
This measures logging consistency, not whether nutrient targets were met.

`DELETE /consume/me` deletes one or more logs belonging to the authenticated
user. Send their IDs as `{"ids":[1,2]}`; a single ID uses a one-item list.
This works with either `GET /consume/me` grouping mode because each consume
entry includes its ID. If any requested ID is not found for that user, the
request returns 404 and deletes none of them.

First-page request:

```http
GET /consume/me?meal_type=breakfast&start_date=2026-11-20&end_date=2026-11-23&limit=2 HTTP/1.1
Authorization: Bearer <access_token>
```

Example response:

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
              "total_calories": 80,
              "water": 10.1,
              "group_id": 1,
              "type_id": 1
            },
            "portion_g": 100.0,
            "consumed_at": "2026-11-20T08:00:00Z"
          }
        ]
      }
    ],
    "next_cursor": "<opaque timestamp cursor>",
    "has_more": true
  }
}
```

To opt into date grouping, omit `meal_type` to include all meals, or pass it to
filter the grouped results:

```http
GET /consume/me?group_by=consumed_at&start_date=2026-11-20&end_date=2026-11-21&limit=1 HTTP/1.1
Authorization: Bearer <access_token>
```

Grouped response example:

```json
{
  "message": "Consumption logs retrieved successfully",
  "data": {
    "items": [
      {
        "consumed_at": "261121",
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
              "total_calories": 80,
              "water": 10.1,
              "group_id": 1,
              "type_id": 1
            },
            "portion_g": 100.0,
            "consumed_at": "2026-11-21T08:00:00Z"
          }
        ]
      }
    ],
    "next_cursor": "261120",
    "has_more": true
  }
}
```

In grouped mode, `next_cursor` is the calendar day before the last returned
group, formatted as `YYMMDD`. It is inclusive: passing it back returns groups
on that date and earlier. For example, a last group of `261121` returns
`"next_cursor": "261120"`. Use a date range (rather than an exact
`consumed_at` filter) to paginate across multiple days.

```http
GET /consume/me?group_by=consumed_at&start_date=2026-11-20&end_date=2026-11-21&limit=1&cursor=261120 HTTP/1.1
Authorization: Bearer <access_token>
```

For ungrouped responses, pass the opaque `next_cursor` back unchanged with the
same filters and limit.

When there are no more results, the response has `"next_cursor": null` and
`"has_more": false`. If no records match the filters, `"items"` is an empty
array.

The user's height must be set to calculate calorie needs. The endpoint returns
`404` if the user has no profile and `422` if the profile cannot produce a
positive calorie target.

## Allergens

`GET /allergens/` returns allergens ordered by ID with cursor pagination
(`cursor` and `limit` query parameters). `GET /allergens/all` returns the full
list without pagination. Both endpoints use the standard `{message, data}`
response envelope.