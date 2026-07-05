"""お気に入り(favorite)関連のPydanticスキーマ。"""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FavoriteCreate(BaseModel):
    is_public: bool = True  # デフォルトで公開


class FavoriteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    post_id: uuid.UUID
    is_public: bool
    created_at: datetime
