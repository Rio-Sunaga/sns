"""投稿へのお気に入り(favorite)エンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import Post, User
from schemas.favorite import FavoriteCreate, FavoriteRead
from services.favorite import FavoriteService

router = APIRouter(prefix="/posts/{post_id}/favorite", tags=["favorites"])


@router.put("", response_model=FavoriteRead)
def set_favorite(
    post_id: uuid.UUID,
    payload: FavoriteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")

    favorite = FavoriteService(db).set_favorite(current_user, post, payload.is_public)
    db.commit()
    db.refresh(favorite)
    return favorite


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def remove_favorite(
    post_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")

    FavoriteService(db).remove_favorite(current_user, post)
    db.commit()
