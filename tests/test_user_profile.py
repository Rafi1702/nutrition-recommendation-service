from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import Integer

from nutrition_recommendation.storage.models.user import ActivityLevel, UserProfileEntity


def _birth_date_for_age_30() -> datetime:
    today = datetime.today()
    return today.replace(year=today.year - 30)


def test_get_bmi_calculates_from_weight_and_height_in_centimeters():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=175,
        account_id=1,
    )

    assert profile.get_bmi() == 22.86
    assert profile.to_dict()["bmi"] == 22.86


def test_height_is_a_required_integer_column():
    height_column = UserProfileEntity.__table__.c.height

    assert isinstance(height_column.type, Integer)
    assert height_column.nullable is False


def test_get_bmi_rejects_nonpositive_height():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=175,
        account_id=1,
    )

    with pytest.raises(
        ValueError, match="height must be greater than zero centimeters"
    ):
        profile.height = 0


@pytest.mark.parametrize(
    ("gender", "expected_bmr"),
    [
        ("male", 1695.67),
        ("female", 1507.13),
    ],
)
def test_get_bmr_uses_revised_harris_benedict(gender, expected_bmr):
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender=gender,
        weight=70,
        height=175,
        account_id=1,
    )

    assert profile.get_bmr() == expected_bmr


def test_get_bmr_rejects_unsupported_gender():
    with pytest.raises(ValueError, match="gender must be one of:"):
        UserProfileEntity(
            birth=_birth_date_for_age_30(),
            gender="other",
            weight=70,
            height=175,
            account_id=1,
        )


@pytest.mark.parametrize(
    ("activity", "multiplier"),
    [
        (ActivityLevel.SEDENTARY.value, 1.2),
        (ActivityLevel.LIGHT.value, 1.375),
        (ActivityLevel.MODERATE.value, 1.55),
        (ActivityLevel.VERY_ACTIVE.value, 1.725),
        (ActivityLevel.EXTRA_ACTIVE.value, 1.9),
    ],
)
def test_get_activity_multiplier_for_each_activity_level(activity, multiplier):
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=175,
        activity=activity,
        account_id=1,
    )

    assert profile.get_activity_multiplier() == multiplier
    assert profile.get_tdee() == round(profile.get_bmr() * multiplier, 2)


def test_activity_defaults_to_sedentary():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=175,
        account_id=1,
    )

    assert profile.get_activity_multiplier() == 1.2
    assert profile.to_dict()["activity"] == ActivityLevel.SEDENTARY.value


def test_entity_rejects_nonpositive_weight_and_future_birth():
    with pytest.raises(ValueError, match="weight must be greater than zero kilograms"):
        UserProfileEntity(
            birth=_birth_date_for_age_30(),
            gender="male",
            weight=0,
            height=175,
            account_id=1,
        )

    with pytest.raises(ValueError, match="birth must not be in the future"):
        UserProfileEntity(
            birth=datetime.combine(
                date.today() + timedelta(days=1), datetime.min.time()
            ),
            gender="male",
            weight=70,
            height=175,
            account_id=1,
        )


def test_get_activity_multiplier_rejects_unsupported_activity_level():
    with pytest.raises(ValueError, match="activity must be one of:"):
        UserProfileEntity(
            birth=_birth_date_for_age_30(),
            gender="male",
            weight=70,
            height=175,
            activity="unknown",
            account_id=1,
        )
