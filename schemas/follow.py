"""フォロー関連のPydanticスキーマ。"""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FollowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    follower_id: uuid.UUID
    followed_id: uuid.UUID
    created_at: datetime
