"""フォロー関連のエンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas.follow import FollowRead
from services.follow import CannotFollowSelfError, FollowService

router = APIRouter(prefix="/users/{user_id}/follow", tags=["follows"])


@router.put("", response_model=FollowRead)
def follow_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="ユーザーが見つかりません")

    try:
        follow = FollowService(db).follow(current_user, user_id)
    except CannotFollowSelfError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    db.commit()
    db.refresh(follow)
    return follow


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def unfollow_user(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    FollowService(db).unfollow(current_user, user_id)
    db.commit()
