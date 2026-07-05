"""パスワードハッシュ化とJWTの発行・検証をまとめたモジュール。"""
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from jose import JWTError, jwt

from config import settings

TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_EMAIL_VERIFICATION = "email_verification"
TOKEN_TYPE_PASSWORD_RESET = "password_reset"

# bcryptは72バイトまでしか見ない仕様のため、それより長いパスワードは切り詰める。
# (passlibは新しいbcryptパッケージとの互換性問題が頻発するため、直接bcryptを使う)
_BCRYPT_MAX_BYTES = 72


def hash_password(plain_password: str) -> str:
    pw_bytes = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    hashed = bcrypt.hashpw(pw_bytes, bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    pw_bytes = plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]
    return bcrypt.checkpw(pw_bytes, hashed_password.encode("utf-8"))


def generate_refresh_token() -> str:
    """十分なエントロピーを持つランダム文字列を生成する(URL-safe)。"""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """ランダムな高エントロピー値なので、bcryptのような低速ハッシュは不要。
    SHA-256で十分(総当たり耐性は値のエントロピー自体が担保している)。
    """
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class InvalidTokenError(Exception):
    pass


def _create_token(
    user_id: uuid.UUID,
    token_type: str,
    expires_delta: timedelta,
    token_version: int | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    if token_version is not None:
        payload["tv"] = token_version
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: uuid.UUID, token_version: int) -> str:
    """tv(token_version)を埋め込む。パスワードリセット等でユーザーの
    token_versionが変わると、既に発行済みのアクセストークンは全て無効になる。
    """
    return _create_token(
        user_id, TOKEN_TYPE_ACCESS, timedelta(minutes=settings.access_token_expire_minutes), token_version
    )


def create_email_verification_token(user_id: uuid.UUID) -> str:
    return _create_token(
        user_id,
        TOKEN_TYPE_EMAIL_VERIFICATION,
        timedelta(minutes=settings.email_verification_token_expire_minutes),
    )


def create_password_reset_token(user_id: uuid.UUID, token_version: int) -> str:
    """tvを埋め込むことで、発行後にパスワードが変更された場合(=token_versionが
    進んだ場合)、同じリセットトークンを再利用できないようにする(使い捨て化)。
    """
    return _create_token(
        user_id,
        TOKEN_TYPE_PASSWORD_RESET,
        timedelta(minutes=settings.password_reset_token_expire_minutes),
        token_version,
    )


def decode_token(token: str, expected_type: str) -> dict[str, Any]:
    """トークンを検証し、payload全体を返す。type不一致や期限切れはInvalidTokenErrorにする。
    呼び出し側で payload["sub"](ユーザーID)や payload.get("tv")(トークンバージョン)を
    必要に応じて取り出す。
    """
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        raise InvalidTokenError("トークンが無効です")

    if payload.get("type") != expected_type:
        raise InvalidTokenError("トークンの種類が正しくありません")

    if payload.get("sub") is None:
        raise InvalidTokenError("トークンにユーザー情報がありません")

    return payload


def get_user_id_from_payload(payload: dict[str, Any]) -> uuid.UUID:
    try:
        return uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        raise InvalidTokenError("トークンのユーザーIDが不正です")
