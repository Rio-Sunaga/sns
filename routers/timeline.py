"""タイムライン取得のエンドポイント。"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas.post import PostFeedItem, TimelinePage
from services.pagination import InvalidCursorError
from services.timeline import DEFAULT_PAGE_SIZE, CategoryNotFoundError, TimelineService, to_feed_item_dict

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("/category/{slug}", response_model=TimelinePage)
def get_category_timeline(
    slug: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=50),
    db: Session = Depends(get_db),
):
    service = TimelineService(db)
    try:
        posts, next_cursor = service.get_category_timeline(slug, cursor=cursor, page_size=limit)
    except CategoryNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except InvalidCursorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    items = [PostFeedItem.model_validate(to_feed_item_dict(p)) for p in posts]
    return TimelinePage(items=items, next_cursor=next_cursor)


@router.get("/following", response_model=TimelinePage)
def get_following_timeline(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = TimelineService(db)
    try:
        posts, next_cursor = service.get_following_timeline(current_user, cursor=cursor, page_size=limit)
    except InvalidCursorError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    items = [PostFeedItem.model_validate(to_feed_item_dict(p)) for p in posts]
    return TimelinePage(items=items, next_cursor=next_cursor)
