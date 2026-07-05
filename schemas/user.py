"""ユーザーの公開情報用スキーマ(他人のプロフィール表示などに使う)。"""
import uuid

from pydantic import BaseModel, ConfigDict, Field


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    bio: str | None = None


class UserUpdate(BaseModel):
    """自分のプロフィール編集用。指定したフィールドだけ更新する(部分更新)。"""

    display_name: str | None = Field(None, min_length=1, max_length=100)
    bio: str | None = Field(None, max_length=500)
