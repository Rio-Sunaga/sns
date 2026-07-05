"""高評価/低評価関連のPydanticスキーマ。"""
import uuid

from pydantic import BaseModel


class RatingCreate(BaseModel):
    value: bool  # True=高評価, False=低評価


class RatingRead(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    value: bool | None
