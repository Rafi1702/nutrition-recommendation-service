import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, HTTPException, status
from passlib.context import CryptContext

from nutrition_recommendation.service.dto import AccountRequestDto
from nutrition_recommendation.service.utils import async_error_handler
from nutrition_recommendation.storage.db import SessionLocal
from nutrition_recommendation.storage.models import AccountEntity

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

token = {
    "refresh_token": {
        "value": os.getenv("REFRESH_TOKEN"),
        "expires_at": datetime.now(timezone.utc) + timedelta(days=7),
        "algorithm": "HS256",
    },
    "access_token": {
        "value": os.getenv("ACCESS_TOKEN"),
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=60),
        "algorithm": "HS256",
    }
}



@router.post("/sign_up")
@async_error_handler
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
                detail="Username already registered",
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


@router.post("/sign_in")
@async_error_handler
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

        access_token_config = token["access_token"]
        if not access_token_config["value"]:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Access token signing key is not configured",
            )

        payload = {
            "sub": str(db_account.id),
            "username": db_account.username,
            "exp": access_token_config["expires_at"],
        }
        encoded_access_token = jwt.encode(
            payload,
            access_token_config["value"],
            algorithm=access_token_config["algorithm"],
        )

        return {
            "access_token": encoded_access_token,
            "token_type": "bearer",
            "expires_at": access_token_config["expires_at"].isoformat(),
        }

    
