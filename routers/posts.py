"""投稿関連のエンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import Post, PostCategory, PostImage, User
from schemas.post import PostCreate, PostRead
from services.post_limit import PostLimitExceededError, PostLimitService, PostingRestrictedError

router = APIRouter(prefix="/posts", tags=["posts"])


@router.post("", response_model=PostRead, status_code=status.HTTP_201_CREATED)
def create_post(
    payload: PostCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if len(payload.image_urls) > 4:
        raise HTTPException(status_code=422, detail="画像は最大4枚までです")

    try:
        PostLimitService(db).check_can_post(current_user)
    except PostingRestrictedError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except PostLimitExceededError as e:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e))

    post = Post(user_id=current_user.id, content=payload.content)
    db.add(post)
    db.flush()  # post.id を確定させる

    for category_id in payload.category_ids:
        db.add(PostCategory(post_id=post.id, category_id=category_id))

    for i, url in enumerate(payload.image_urls):
        db.add(PostImage(post_id=post.id, image_url=url, position=i))

    db.commit()
    db.refresh(post)
    return post


@router.get("/{post_id}", response_model=PostRead)
def get_post(post_id: uuid.UUID, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")
    return post
