from datetime import UTC, date, datetime, time, timedelta

from nutrition_recommendation.storage.db import Base, SessionLocal, engine
from nutrition_recommendation.storage.models.consume import ConsumeEntity, MealType
from nutrition_recommendation.storage.models.food import (
    FoodEntity,
    FoodGroupEntity,
    FoodTypeEntity,
)
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.models.allergens import AllergensEntity

CONSUME_MEAL_TYPES = (MealType.BREAKFAST, MealType.LUNCH, MealType.DINNER)
CONSUMES_PER_DATE = 10
SEED_CONSUME_USER_ID = 1
SEED_CONSUME_DATES = (date(2026, 11, 24), date(2026, 11, 25))
SEED_CONSUME_CURRENT_TIMESTAMP = datetime(
    2026, 11, 25, 16, 54, 2, 218000, tzinfo=UTC
)
ALLERGEN_NAMES = (
    "susu",
    "telur",
    "kacang tanah",
    "kacang pohon",
    "gandum",
    "kedelai",
    "ikan",
    "kerang-kerangan",
    "wijen",
)

def run_seeding_master():
  db = SessionLocal()
  try:
    print("Memulai seeding master data (Group & Type)...")

    # 1. Seeding Data Food Groups (berdasarkan gambar pertama)
    group_names = [
        "Serealia",
        "Umbi Berpati",
        "Kacang-Kacangan",
        "Sayuran",
        "Buah",
        "Daging",
        "Ikan/Kerang/Udang dll",
        "Telur",
        "Susu",
        "Minyak/Lemak",
        "Konfeksioneri",
        "Bumbu",
        "Minuman Non Alkohol",
    ]

    # Cek agar tidak duplikat jika sudah pernah diseed
    existing_group = db.query(FoodGroupEntity).first()
    if not existing_group:
      groups_to_add = [FoodGroupEntity(name=name) for name in group_names]
      db.add_all(groups_to_add)
      db.commit()
      print(f"Berhasil menambahkan {len(group_names)} data Food Groups.")
    else:
      print("Data Food Groups sudah ada, dilewati.")

    # 2. Seeding Data Food Types (berdasarkan gambar kedua)
    type_names = ["Mentah (Raw)", "Olahan (Processed)"]

    existing_type = db.query(FoodTypeEntity).first()
    if not existing_type:
      types_to_add = [FoodTypeEntity(name=name) for name in type_names]
      db.add_all(types_to_add)
      db.commit()
      print(f"Berhasil menambahkan {len(type_names)} data Food Types.")
    else:
      print("Data Food Types sudah ada, dilewati.")

    print("Proses seeding master data selesai!")

  except Exception as e:
    db.rollback()
    print(f"Seeding master gagal: {e}")
  finally:
    db.close()


def run_seeding_allergens() -> int:
    db = SessionLocal()
    try:
      existing_names = {
          name
          for (name,) in db.query(AllergensEntity.name)
          .filter(AllergensEntity.name.in_(ALLERGEN_NAMES))
          .all()
      }
      missing_names = [
          name for name in ALLERGEN_NAMES if name not in existing_names
      ]
      if not missing_names:
          return 0

      db.add_all(AllergensEntity(name=name) for name in missing_names)
      db.commit()
      return len(missing_names)
    except Exception:
      db.rollback()
      raise
    finally:
      db.close()


def run_seeding_test_consumes() -> int:
  db = SessionLocal()
  try:
    profile = db.get(UserProfileEntity, SEED_CONSUME_USER_ID)
    if profile is None:
      raise ValueError(
          f"User profile {SEED_CONSUME_USER_ID} was not found"
      )

    foods = (
        db.query(FoodEntity)
        .order_by(FoodEntity.id)
        .limit(CONSUMES_PER_DATE)
        .all()
    )
    if len(foods) < CONSUMES_PER_DATE:
      raise ValueError(
          f"At least {CONSUMES_PER_DATE} foods are required to seed consumes"
      )

    food_indexes = {food.id: index for index, food in enumerate(foods)}
    seeded_count = 0
    for seed_date in SEED_CONSUME_DATES:
      start_of_day = datetime.combine(seed_date, time.min, tzinfo=UTC)
      end_of_day = start_of_day + timedelta(days=1)
      existing_consumes = (
          db.query(ConsumeEntity)
          .filter(
              ConsumeEntity.user_id == profile.id,
              ConsumeEntity.consumed_at >= start_of_day,
              ConsumeEntity.consumed_at < end_of_day,
          )
          .all()
      )
      if len(existing_consumes) > CONSUMES_PER_DATE:
        raise ValueError(
            f"User profile {profile.id} already has more than "
            f"{CONSUMES_PER_DATE} consumes on {seed_date}"
        )

      existing_food_ids = {consume.food_id for consume in existing_consumes}
      missing_count = CONSUMES_PER_DATE - len(existing_consumes)
      missing_foods = [
          food for food in foods if food.id not in existing_food_ids
      ][:missing_count]
      if len(missing_foods) < missing_count:
        raise ValueError(
            f"Not enough unused foods to seed {seed_date} consumes"
        )

      for food in missing_foods:
        index = food_indexes[food.id]
        consumed_at = start_of_day + timedelta(hours=8 + index)
        if (
            seed_date == date(2026, 11, 25)
            and index == CONSUMES_PER_DATE - 1
        ):
          consumed_at = SEED_CONSUME_CURRENT_TIMESTAMP
        db.add(
            ConsumeEntity(
                user_id=profile.id,
                food_id=food.id,
                meal_type=CONSUME_MEAL_TYPES[index % len(CONSUME_MEAL_TYPES)],
                portion_g=100,
                consumed_at=consumed_at,
            )
        )
        seeded_count += 1

    db.commit()
    print(
        f"Added {seeded_count} consume rows for user profile "
        f"{profile.id} (10 per date)."
    )
    return seeded_count
  except Exception:
    db.rollback()
    raise
  finally:
    db.close()


if __name__ == "__main__":
  try:
    run_seeding_master()
    run_seeding_allergens()
    run_seeding_test_consumes()
  except Exception as e:
    print(f"[Error]: {e}")
  