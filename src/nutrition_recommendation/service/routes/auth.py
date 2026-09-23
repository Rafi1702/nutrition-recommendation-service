import os
from datetime import datetime, timedelta

import jwt
from fastapi import APIRouter, HTTPException, status
from passlib.context import CryptContext

from nutrition_recommendation.service.dto.account import AccountRequestDto
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models.account import AccountEntity

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "nutrition-secret-key")
JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = 60


@router.post("/signup")
async def signUp(account: AccountRequestDto):
    with SessionLocal() as session:
        existing_account = (
            session.query(AccountEntity)
            .filter(AccountEntity.username == account.username)
            .first()
        )

        if existing_account:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                message="Username already registered",
            )

        hashed_password = pwd_context.hash(account.password)
        db_account = AccountEntity(username=account.username, password=hashed_password)

        session.add(db_account)
        session.commit()
        session.refresh(db_account)

        return {
            "message": "User created successfully",
            "user": {"id": db_account.id, "username": db_account.username},
        }


@router.post("/signin")
async def signIn(account: AccountRequestDto):
    with SessionLocal() as session:
        db_account = (
            session.query(AccountEntity)
            .filter(AccountEntity.username == account.username)
            .first()
        )

        if not db_account or not pwd_context.verify(account.password, db_account.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
            )

        expires_at = datetime.utcnow() + timedelta(minutes=JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
        payload = {
            "sub": str(db_account.id),
            "username": db_account.username,
            "exp": expires_at,
        }
        access_token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_at": expires_at.isoformat(),
        }

    
