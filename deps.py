"""ルーターから共通で使う依存性(Depends)をまとめるモジュール。"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from database import get_db
from models import User
from security import TOKEN_TYPE_ACCESS, InvalidTokenError, decode_token, get_user_id_from_payload

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

_credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="認証情報が無効です",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_token(token, expected_type=TOKEN_TYPE_ACCESS)
        user_id = get_user_id_from_payload(payload)
    except InvalidTokenError:
        raise _credentials_exception

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _credentials_exception

    # パスワードリセット等でtoken_versionが進んでいたら、
    # このアクセストークンは既に無効(全セッションログアウト済み)
    if payload.get("tv") != user.token_version:
        raise _credentials_exception

    return user


_oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)


def get_current_user_optional(
    token: str | None = Depends(_oauth2_scheme_optional),
    db: Session = Depends(get_db),
) -> User | None:
    """ログイン必須ではないが、ログインしていれば挙動を変えたいエンドポイント用
    (例: 他人の非公開お気に入りを隠す際、本人かどうかの判定に使う)。
    トークンが無い/無効でも例外にせずNoneを返す。
    """
    if token is None:
        return None
    try:
        payload = decode_token(token, expected_type=TOKEN_TYPE_ACCESS)
        user_id = get_user_id_from_payload(payload)
    except InvalidTokenError:
        return None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    if payload.get("tv") != user.token_version:
        return None

    return user
