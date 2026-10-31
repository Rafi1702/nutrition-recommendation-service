# Food recommendations

`GET /foods/recommendations` returns food options for the authenticated user's
breakfast, lunch, and dinner calorie needs. Each option includes a recommended
portion in grams, estimated calories, quantified nutrients, and a cosine
similarity score from 0 to 1. Foods are ranked by cosine similarity between
their carbohydrate, protein, and fat content at the recommended portion and
the meal's target macronutrients. Food nutrition values are treated as values
per 100 g. Targets use a 50% carbohydrate, 20% protein, and 30% fat calorie
split; these are general defaults, not medical or individualized clinical
advice.

The user's height must be set to calculate calorie needs. The endpoint returns
`404` if the user has no profile or there are no foods with positive calorie
values, and `422` if the profile cannot produce a positive calorie target.

## Allergens

`GET /allergens/` returns allergens ordered by ID with cursor pagination
(`cursor` and `limit` query parameters). `GET /allergens/all` returns the full
list without pagination. Both endpoints use the standard `{message, data}`
response envelope.