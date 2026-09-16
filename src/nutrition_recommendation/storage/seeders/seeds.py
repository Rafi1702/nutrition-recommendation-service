from nutrition_recommendation.storage.db import SessionLocal, engine, Base
from nutrition_recommendation.storage.models.food import FoodGroupEntity, FoodTypeEntity  # Sesuaikan nama model FoodType Anda

def init_db():
  Base.metadata.create_all(bind=engine)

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


if __name__ == "__main__":
  try:
    init_db()
    run_seeding_master()
  except Exception as e:
    print(f"[Error]: {e}")
  