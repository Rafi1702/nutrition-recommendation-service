from datetime import datetime

import pytest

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


def test_get_bmi_returns_none_when_height_is_not_set():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=None,
        account_id=1,
    )

    assert profile.get_bmi() is None


def test_get_bmi_rejects_nonpositive_height():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=0,
        account_id=1,
    )

    with pytest.raises(ValueError, match="Height must be greater than zero centimeters"):
        profile.get_bmi()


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


def test_get_bmr_returns_none_when_height_is_not_set():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=None,
        account_id=1,
    )

    assert profile.get_bmr() is None


def test_get_bmr_rejects_unsupported_gender():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="other",
        weight=70,
        height=175,
        account_id=1,
    )

    with pytest.raises(ValueError, match="Unsupported gender for BMR calculation"):
        profile.get_bmr()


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
        account_id=1,
    )

    assert profile.get_activity_multiplier() == 1.2
    assert profile.to_dict()["activity"] == ActivityLevel.SEDENTARY.value


def test_get_tdee_returns_none_when_height_is_not_set():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        account_id=1,
    )

    assert profile.get_tdee() is None


def test_get_activity_multiplier_rejects_unsupported_activity_level():
    profile = UserProfileEntity(
        birth=_birth_date_for_age_30(),
        gender="male",
        weight=70,
        height=175,
        activity="unknown",
        account_id=1,
    )

    with pytest.raises(ValueError, match="Unsupported activity level"):
        profile.get_activity_multiplier()
