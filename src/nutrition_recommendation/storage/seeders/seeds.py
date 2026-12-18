import random
from datetime import UTC, date, datetime, time, timedelta

from nutrition_recommendation.storage.db import Base, SessionLocal, engine
from nutrition_recommendation.storage.models.consume import ConsumeEntity, MealType
from nutrition_recommendation.storage.models.food import (
    AvailableTimes,
    FoodEntity,
    FoodGroupEntity,
    FoodTypeEntity,
)
from nutrition_recommendation.storage.models.user import UserProfileEntity
from nutrition_recommendation.storage.models.allergens import AllergensEntity
from nutrition_recommendation.storage.models.allergens_keywords import (
    AllergensKeywordsEntity,
)
from nutrition_recommendation.storage.models.health_problems import (
    HealthProblemEntity,
    HealthSeverity,
)

CONSUME_MEAL_TYPES = (MealType.BREAKFAST, MealType.LUNCH, MealType.DINNER)
CONSUMES_PER_DATE = 10
SEED_CONSUME_USER_ID = 1
SEED_CONSUME_DAYS_BEFORE_TODAY = 30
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
ALLERGEN_KEYWORDS = {
    "susu": ("susu", "krim", "keju"),
    "kacang pohon": (
        "almon",
        "kenari",
        "kacang mete",
        "kacang hazel",
        "biji jambu monyet",
    ),
    "gandum": ("gandum", "roti", "biskuit", "kerupuk mie"),
}
HEALTH_PROBLEM_SEEDS = (
    (
        "Diabetes mellitus",
        "Batasi gula tambahan dan karbohidrat sederhana.",
        HealthSeverity.MODERATE,
    ),
    (
        "Hipertensi",
        "Batasi natrium dan makanan tinggi garam.",
        HealthSeverity.MODERATE,
    ),
    (
        "Penyakit jantung koroner",
        "Batasi lemak jenuh, lemak trans, dan natrium.",
        HealthSeverity.SEVERE,
    ),
    (
        "Dislipidemia",
        "Batasi lemak jenuh dan lemak trans.",
        HealthSeverity.MILD,
    ),
    (
        "Obesitas",
        "Batasi makanan tinggi kalori dan gula tambahan.",
        HealthSeverity.MODERATE,
    ),
    (
        "Penyakit ginjal kronis",
        "Batasi natrium, fosfor, dan kalium sesuai kebutuhan.",
        HealthSeverity.SEVERE,
    ),
    (
        "Penyakit hati",
        "Batasi alkohol, natrium, dan lemak jenuh.",
        HealthSeverity.SEVERE,
    ),
    (
        "Asam urat",
        "Batasi makanan tinggi purin seperti jeroan.",
        HealthSeverity.MODERATE,
    ),
    (
        "Alergi makanan",
        "Hindari makanan alergen sesuai diagnosis.",
        HealthSeverity.SEVERE,
    ),
    (
        "Intoleransi laktosa",
        "Hindari atau batasi makanan mengandung laktosa.",
        HealthSeverity.MILD,
    ),
)


def _get_seed_consume_dates(today: date) -> tuple[date, ...]:
    return tuple(
        today - timedelta(days=days_before_today)
        for days_before_today in range(
            SEED_CONSUME_DAYS_BEFORE_TODAY, -1, -1
        )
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


def run_seeding_allergens_keywords() -> int:
    db = SessionLocal()
    try:
      allergen_names = tuple(ALLERGEN_KEYWORDS)
      allergens = (
          db.query(AllergensEntity)
          .filter(AllergensEntity.name.in_(allergen_names))
          .all()
      )
      allergen_ids = {allergen.name: allergen.id for allergen in allergens}
      missing_allergens = set(allergen_names) - allergen_ids.keys()
      if missing_allergens:
          raise ValueError(
              "Cannot seed keywords without allergens: "
              + ", ".join(sorted(missing_allergens))
          )

      allergen_ids_to_names = {
          allergen_id: name for name, allergen_id in allergen_ids.items()
      }
      existing_keywords = {
          (allergen_ids_to_names[keyword.allergen_id], keyword.keyword)
          for keyword in (
              db.query(AllergensKeywordsEntity)
              .filter(
                  AllergensKeywordsEntity.allergen_id.in_(
                      allergen_ids.values()
                  )
              )
              .all()
          )
      }
      missing_keywords = [
          AllergensKeywordsEntity(
              allergen_id=allergen_ids[allergen_name],
              keyword=keyword,
          )
          for allergen_name, keywords in ALLERGEN_KEYWORDS.items()
          for keyword in keywords
          if (allergen_name, keyword) not in existing_keywords
      ]
      if not missing_keywords:
          return 0

      db.add_all(missing_keywords)
      db.commit()
      return len(missing_keywords)
    except Exception:
      db.rollback()
      raise
    finally:
      db.close()


def run_seeding_health_problems() -> int:
    db = SessionLocal()
    try:
      seed_names = tuple(name for name, _, _ in HEALTH_PROBLEM_SEEDS)
      existing_names = {
          name
          for (name,) in db.query(HealthProblemEntity.name)
          .filter(HealthProblemEntity.name.in_(seed_names))
          .all()
      }
      missing_seeds = [
          seed for seed in HEALTH_PROBLEM_SEEDS
          if seed[0] not in existing_names
      ]
      if not missing_seeds:
          return 0

      now = datetime.now(UTC)
      db.add_all(
          HealthProblemEntity(
              name=name,
              description=description,
              severity=severity,
              created_at=now,
              updated_at=now,
          )
          for name, description, severity in missing_seeds
      )
      db.commit()
      return len(missing_seeds)
    except Exception:
      db.rollback()
      raise
    finally:
      db.close()


def run_seeding_food_available_times() -> int:
    db = SessionLocal()
    try:
      foods = db.query(FoodEntity).all()
      if not foods:
          return 0

      available_times = tuple(AvailableTimes)
      for food in foods:
          food.available_time = random.choice(available_times)

      db.commit()
      return len(foods)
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
        .all()
    )
    if len(foods) < CONSUMES_PER_DATE:
      raise ValueError(
          f"At least {CONSUMES_PER_DATE} foods are required to seed consumes"
      )

    seeded_count = 0
    for seed_date in _get_seed_consume_dates(date.today()):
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
      available_foods = [
          food for food in foods if food.id not in existing_food_ids
      ]
      if len(available_foods) < missing_count:
        raise ValueError(
            f"Not enough unused foods to seed {seed_date} consumes"
        )
      missing_foods = random.sample(available_foods, missing_count)

      for index, food in enumerate(missing_foods, start=len(existing_consumes)):
        consumed_at = start_of_day + timedelta(hours=8 + index)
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
    run_seeding_allergens_keywords()
    run_seeding_health_problems()
    run_seeding_food_available_times()
    run_seeding_test_consumes()
  except Exception as e:
    print(f"[Error]: {e}")
  