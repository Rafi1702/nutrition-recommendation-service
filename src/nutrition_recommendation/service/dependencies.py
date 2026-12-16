from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from nutrition_recommendation.storage.db import get_db
from nutrition_recommendation.storage.models.user import UserProfileEntity


def check_user_profile(session: Session, account_id: int) -> UserProfileEntity:
    user_profile = (
        session.query(UserProfileEntity)
        .filter(UserProfileEntity.account_id == account_id)
        .first()
    )
    if user_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )
    return user_profile


def require_user_profile(
    request: Request,
    session: Session = Depends(get_db),
) -> UserProfileEntity:
    return check_user_profile(session, int(request.state.user_id))
