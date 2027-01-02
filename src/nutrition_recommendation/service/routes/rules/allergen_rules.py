from collections.abc import Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from nutrition_recommendation.storage.models.allergens import AllergensEntity


def expand_user_allergens(
    db: Session,
    user_base_allergens: Iterable[str | AllergensEntity | None] | None,
) -> set[str]:
    allergen_names = {
        normalized_name
        for allergen in (user_base_allergens or [])
        if (
            normalized_name := (
                allergen.normalized_name
                if isinstance(allergen, AllergensEntity)
                else allergen.strip().casefold()
                if isinstance(allergen, str)
                else None
            )
        )
    }
    if not allergen_names:
        return set()

    allergens = (
        db.query(AllergensEntity)
        .filter(func.lower(AllergensEntity.name).in_(allergen_names))
        .all()
    )
    expanded = set(allergen_names)
    for allergen in allergens:
        if allergen.normalized_name is not None:
            expanded.add(allergen.normalized_name)
        expanded.update(
            keyword.normalized_keyword
            for keyword in allergen.keywords
            if keyword.normalized_keyword is not None
        )
    return expanded
