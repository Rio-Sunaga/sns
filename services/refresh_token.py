"""リフレッシュトークンのサービス層。

方式: ローテーション + 再利用検知
- ログイン時にアクセストークン(短命)とリフレッシュトークン(長命)を発行する
- リフレッシュトークンは使うたびに無効化し、新しいものを発行する(使い捨て)
- 既に無効化済みのリフレッシュトークンが再度使われた場合、盗用の疑いとして
  そのユーザーの全リフレッシュトークン・アクセストークンをまとめて無効化する
  (token_versionを進めることでアクセストークンも道連れにする)
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from config import settings
from models import RefreshToken, User
from security import generate_refresh_token, hash_refresh_token


class InvalidRefreshTokenError(Exception):
    pass


class RefreshTokenReuseDetectedError(Exception):
    """既に使用済み(ローテーション済み)のリフレッシュトークンが再度提示された場合。
    盗用の可能性があるため、呼び出し側は全セッション無効化の対応を取ったことを
    ユーザーに伝えてよい。
    """


class RefreshTokenService:
    def __init__(self, db: Session):
        self.db = db

    def issue(self, user: User) -> tuple[RefreshToken, str]:
        raw_token = generate_refresh_token()
        expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)

        refresh_token = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_token),
            expires_at=expires_at,
        )
        self.db.add(refresh_token)
        self.db.flush()
        return refresh_token, raw_token

    def rotate(self, raw_token: str) -> tuple[User, RefreshToken, str]:
        """raw_tokenを検証し、無効化した上で新しいリフレッシュトークンを発行する。
        戻り値: (ユーザー, 新しいRefreshTokenレコード, 新しい生トークン文字列)
        """
        token_hash = hash_refresh_token(raw_token)
        existing = self.db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).one_or_none()

        if existing is None:
            raise InvalidRefreshTokenError("リフレッシュトークンが無効です")

        now = datetime.now(timezone.utc)

        if existing.revoked_at is not None:
            # 既に無効化済み(=ローテーション済み)のトークンが再提示された。
            # 盗用の可能性があるため、このユーザーの全セッションを無効化する。
            self.revoke_all_for_user(existing.user_id)
            raise RefreshTokenReuseDetectedError()

        if existing.expires_at < now:
            raise InvalidRefreshTokenError("リフレッシュトークンの有効期限が切れています")

        user = self.db.get(User, existing.user_id)
        if user is None or not user.is_active:
            raise InvalidRefreshTokenError("リフレッシュトークンが無効です")

        new_refresh_token, new_raw_token = self.issue(user)

        existing.revoked_at = now
        existing.replaced_by_id = new_refresh_token.id
        self.db.add(existing)

        return user, new_refresh_token, new_raw_token

    def revoke(self, raw_token: str) -> None:
        """ログアウト時に、提示された1つのリフレッシュトークンだけを無効化する。"""
        token_hash = hash_refresh_token(raw_token)
        existing = self.db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).one_or_none()
        if existing is not None and existing.revoked_at is None:
            existing.revoked_at = datetime.now(timezone.utc)
            self.db.add(existing)

    def revoke_all_for_user(self, user_id) -> None:
        now = datetime.now(timezone.utc)
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        # アクセストークンも道連れで無効化(token_versionを進める)
        self.db.execute(update(User).where(User.id == user_id).values(token_version=User.token_version + 1))
