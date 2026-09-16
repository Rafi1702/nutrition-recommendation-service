from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Contoh menggunakan SQLite lokal
SQLALCHEMY_DATABASE_URL = "sqlite:///./app.db"

# Untuk PostgreSQL, formatnya:
# SQLALCHEMY_DATABASE_URL = "postgresql://username:password@localhost/dbname"

# Membuat engine database
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

# Membuat session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# Base class modern untuk SQLAlchemy 2.0
class Base(DeclarativeBase):
  pass