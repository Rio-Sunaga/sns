"""高評価/低評価のエンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import Post, User
from schemas.rating import RatingCreate, RatingRead
from services.rating import RatingCooldownError, RatingService

router = APIRouter(prefix="/posts/{post_id}/ratings", tags=["ratings"])


@router.put("", response_model=RatingRead)
def rate_post(
    post_id: uuid.UUID,
    payload: RatingCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")

    service = RatingService(db)
    try:
        rating = service.rate_post(post, current_user, payload.value)
    except RatingCooldownError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"低評価はクールダウン中です。解除日時: {e.cooldown_until.isoformat()}",
        )

    db.commit()
    db.refresh(rating)
    return rating


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def retract_rating(
    post_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")

    service = RatingService(db)
    service.retract_rating(post, current_user)
    db.commit()
