"""プロフィール画像(アバター)保存のサービス層。

MVPではローカルディスクに保存する。将来的にS3等の外部ストレージに
切り替える場合は、この関数の中身だけ差し替えれば良いようにしてある。
"""
import uuid
from pathlib import Path

from fastapi import UploadFile

from config import settings

ALLOWED_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class AvatarError(Exception):
    pass


def _avatar_dir() -> Path:
    path = Path(settings.upload_dir) / "avatars"
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_avatar(user_id: uuid.UUID, file: UploadFile) -> str:
    """アップロードされた画像を検証して保存し、公開URL(相対パス)を返す。"""
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise AvatarError("対応していない画像形式です(JPEG/PNG/WEBPのみ)")

    ext = ALLOWED_CONTENT_TYPES[file.content_type]
    max_bytes = settings.max_avatar_size_mb * 1024 * 1024

    contents = file.file.read()
    if len(contents) > max_bytes:
        raise AvatarError(f"画像は{settings.max_avatar_size_mb}MB以内にしてください")

    directory = _avatar_dir()

    # 同じユーザーの古いアバター(拡張子違い)が残らないよう先に削除する
    for old_ext in ALLOWED_CONTENT_TYPES.values():
        old_path = directory / f"{user_id}.{old_ext}"
        if old_path.exists():
            old_path.unlink()

    filename = f"{user_id}.{ext}"
    (directory / filename).write_bytes(contents)

    return f"/uploads/avatars/{filename}"
