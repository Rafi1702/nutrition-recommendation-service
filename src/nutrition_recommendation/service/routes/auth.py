# auth.py
from fastapi import APIRouter
from storage.db import SessionLocal, engine
router = APIRouter()

@router.get("/signup")
async def root():
    # db = SessionLocal()
    try:
        engine.connect()  # Attempt to connect to the database
        return {"message": "Database connection successful!"}
    except Exception as e:
        return {"message": f"Database connection failed: {str(e)}"}

@router.get("/login")
async def login():
    
    return {"message": "Login endpoint"}

    
