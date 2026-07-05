"""投稿関連のPydanticスキーマ(リクエスト/レスポンスの型)。"""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from schemas.user import UserPublic


class PostCreate(BaseModel):
    content: str = Field(..., max_length=2000)
    category_ids: list[uuid.UUID] = Field(default_factory=list)
    image_urls: list[str] = Field(default_factory=list, max_length=4)  # 最大4枚


class PostRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    content: str
    created_at: datetime


class PostFeedItem(BaseModel):
    """タイムライン表示用の1投稿分の情報。"""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author: UserPublic
    content: str
    image_urls: list[str]
    category_slugs: list[str]
    favorite_count: int
    high_rating_count: int
    low_rating_count: int
    created_at: datetime


class TimelinePage(BaseModel):
    items: list[PostFeedItem]
    next_cursor: str | None = None
