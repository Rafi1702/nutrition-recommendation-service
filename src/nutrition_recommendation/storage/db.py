import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Contoh menggunakan SQLite lokal
SQLALCHEMY_DATABASE_URL = "sqlite:////Users/mbp/Desktop/OtherProjects/backend/nutrition-recommendation/app.db"

# Untuk PostgreSQL, formatnya:
# SQLALCHEMY_DATABASE_URL = "postgresql://username:password@localhost/dbname"

try:    
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
    )

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)  
except Exception as e:
    print(f"Error creating database engine or session: {e}")
    sys.exit(1)




# Base class modern untuk SQLAlchemy 2.0
class Base(DeclarativeBase):
  pass