"""カーソルベースのページネーション用ヘルパー。

タイムラインは新着順(created_at DESC, id DESC)で並べる前提。
カーソルは "created_atのISO8601|投稿id" をBase64エンコードしたもの。
"""
import base64
import uuid
from datetime import datetime


class InvalidCursorError(Exception):
    pass


def encode_cursor(created_at: datetime, post_id: uuid.UUID) -> str:
    raw = f"{created_at.isoformat()}|{post_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        created_at_str, post_id_str = raw.split("|")
        return datetime.fromisoformat(created_at_str), uuid.UUID(post_id_str)
    except Exception as e:
        raise InvalidCursorError("カーソルが不正です") from e
