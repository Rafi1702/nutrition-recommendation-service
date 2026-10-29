from datetime import datetime

from nutrition_recommendation.storage.db import SessionLocal, engine, Base
from nutrition_recommendation.storage.models.food import FoodGroupEntity, FoodTypeEntity  # Sesuaikan nama model FoodType Anda
from nutrition_recommendation.storage.models.account import AccountEntity
from nutrition_recommendation.storage.models.consume import ConsumeEntity, MealType
from nutrition_recommendation.storage.models.food import FoodEntity
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.models.allergens import AllergensEntity

CONSUME_MEAL_TYPES = (MealType.BREAKFAST, MealType.LUNCH, MealType.DINNER)
CONSUMES_PER_MEAL = 10
TEST_CONSUME_COUNT = len(CONSUME_MEAL_TYPES) * CONSUMES_PER_MEAL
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


def run_seeding_test_consumes():
  db = SessionLocal()
  try:
    account = db.query(AccountEntity).filter_by(username="tes1").one_or_none()
    if account is None:
      raise ValueError("Account 'tes1' was not found")

    profile = (
        db.query(UserProfileEntity)
        .filter_by(account_id=account.id)
        .one_or_none()
    )
    if profile is None:
      today = datetime.today()
      profile = UserProfileEntity(
          birth=today.replace(year=today.year - 30),
          gender="male",
          weight=70,
          account_id=account.id,
      )
      db.add(profile)
      db.flush()

    foods = (
        db.query(FoodEntity)
        .order_by(FoodEntity.id)
        .limit(TEST_CONSUME_COUNT)
        .all()
    )
    if len(foods) < TEST_CONSUME_COUNT:
      raise ValueError(
          f"At least {TEST_CONSUME_COUNT} foods are required to seed tes1 consumes"
      )

    existing_count = (
        db.query(ConsumeEntity)
        .filter_by(user_id=profile.id)
        .count()
    )
    if existing_count == TEST_CONSUME_COUNT:
      print(f"Consume data already has {TEST_CONSUME_COUNT} rows for tes1, skipped.")
      return 0

    db.query(ConsumeEntity).filter_by(user_id=profile.id).delete(
        synchronize_session=False
    )
    consumes = [
        ConsumeEntity(
            user_id=profile.id,
            food_id=food.id,
        meal_type=CONSUME_MEAL_TYPES[index % len(CONSUME_MEAL_TYPES)],
        )
        for index, food in enumerate(foods)
    ]
    db.add_all(consumes)
    db.commit()
    print(f"Set {len(consumes)} consume rows for tes1 (10 per meal time).")
    return len(consumes)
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
  