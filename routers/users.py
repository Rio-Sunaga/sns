"""ユーザーのプロフィール・フォロー一覧・お気に入り一覧のエンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user, get_current_user_optional
from models import Favorite, Follow, User
from schemas.favorite import FavoriteRead
from schemas.user import UserPublic
from services.avatar import AvatarError, save_avatar

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/me/avatar", response_model=UserPublic)
def upload_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """自分のプロフィール画像をアップロードする(JPEG/PNG/WEBP、5MBまで)。"""
    try:
        avatar_url = save_avatar(current_user.id, file)
    except AvatarError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    current_user.avatar_url = avatar_url
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/{user_id}", response_model=UserPublic)
def get_user_profile(user_id: uuid.UUID, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="ユーザーが見つかりません")
    return user


@router.get("/{user_id}/followers", response_model=list[UserPublic])
def list_followers(user_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="ユーザーが見つかりません")

    return (
        db.query(User)
        .join(Follow, Follow.follower_id == User.id)
        .filter(Follow.followed_id == user_id)
        .order_by(Follow.created_at.desc())
        .all()
    )


@router.get("/{user_id}/following", response_model=list[UserPublic])
def list_following(user_id: uuid.UUID, db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="ユーザーが見つかりません")

    return (
        db.query(User)
        .join(Follow, Follow.followed_id == User.id)
        .filter(Follow.follower_id == user_id)
        .order_by(Follow.created_at.desc())
        .all()
    )


@router.get("/{user_id}/favorites", response_model=list[FavoriteRead])
def list_favorites(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user_optional),
):
    """このユーザーのお気に入り一覧。

    本人が見ている場合は非公開分も含めて全件、それ以外(未ログイン含む)は
    is_public=True のもののみを返す。「他人のお気に入りが見られる」という
    差別化ポイントを実現するエンドポイント。
    """
    if db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="ユーザーが見つかりません")

    query = db.query(Favorite).filter(Favorite.user_id == user_id)
    if current_user is None or current_user.id != user_id:
        query = query.filter(Favorite.is_public.is_(True))

    return query.order_by(Favorite.created_at.desc()).all()
