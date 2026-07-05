"""サインアップ/ログイン/確認メール再送信のサービス層。"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from config import settings
from models import User
from security import (
    create_email_verification_token,
    create_password_reset_token,
    hash_password,
    verify_password,
)
from services.refresh_token import RefreshTokenService


class UsernameAlreadyTakenError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class EmailNotVerifiedError(Exception):
    pass


class InvalidResetTokenError(Exception):
    pass


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def sign_up(self, email: str, username: str, password: str, display_name: str) -> tuple[User, str] | None:
        """ユーザーを作成する。

        username は公開されるハンドルであり、重複チェックの結果を
        隠す実益が薄い(UXのためにも明示的にエラーを返す)。

        一方 email は個人情報であり、「このメールアドレスは登録済みか」を
        外部から判別できてしまう(=ユーザー列挙)のを防ぐため、
        既に登録済みの場合はアカウントを作成せずNoneを返すだけにする。
        呼び出し側は結果に関わらず同じ成功レスポンスを返すこと。
        """
        if self.db.query(User).filter(User.username == username).one_or_none() is not None:
            raise UsernameAlreadyTakenError("このユーザー名は既に使われています")

        # bcryptのハッシュ化には数百ms単位の時間がかかるため、メール重複の有無で
        # 早期returnするとレスポンス時間の差からアカウントの有無を推測されうる
        # (タイミング攻撃)。そのため重複チェックの前に必ずハッシュ化しておく。
        hashed_password = hash_password(password)

        if self.db.query(User).filter(User.email == email).one_or_none() is not None:
            return None

        user = User(
            email=email,
            username=username,
            hashed_password=hashed_password,
            display_name=display_name,
        )
        self.db.add(user)
        self.db.flush()  # user.id を確定させる

        verification_token = create_email_verification_token(user.id)
        user.last_verification_email_sent_at = datetime.now(timezone.utc)
        self.db.add(user)
        return user, verification_token

    def authenticate(self, email: str, password: str) -> User:
        """「メール確認 → ログイン」の流れを前提とし、未認証アカウントの
        ログインはブロックする(EmailNotVerifiedError)。
        """
        user = self.db.query(User).filter(User.email == email).one_or_none()
        if user is None or not verify_password(password, user.hashed_password):
            raise InvalidCredentialsError("メールアドレスまたはパスワードが正しくありません")
        if not user.is_active:
            raise InvalidCredentialsError("このアカウントは無効化されています")
        if not user.is_verified:
            raise EmailNotVerifiedError("メールアドレスの確認が完了していません")
        return user

    def request_email_verification(self, email: str) -> tuple[User, str] | None:
        """確認メールの再送信。

        ユーザー列挙攻撃(メールアドレスが登録済みかどうかを外部から
        判定されてしまう問題)を防ぐため、以下のケースはすべて
        「何も送らずNoneを返す」だけにして、呼び出し側では常に
        同じ成功レスポンスを返すようにする:
          - 該当ユーザーが存在しない
          - 既にメール認証済み
          - クールダウン中(連続送信のリクエスト)
        """
        user = self.db.query(User).filter(User.email == email).one_or_none()
        if user is None:
            return None

        if user.is_verified:
            return None

        now = datetime.now(timezone.utc)
        if user.last_verification_email_sent_at is not None:
            elapsed = (now - user.last_verification_email_sent_at).total_seconds()
            if elapsed < settings.verification_email_resend_cooldown_seconds:
                return None

        token = create_email_verification_token(user.id)
        user.last_verification_email_sent_at = now
        self.db.add(user)
        return user, token

    def request_password_reset(self, email: str) -> tuple[User, str] | None:
        """パスワードリセットメールの送信リクエスト。

        確認メール再送信と同じ理由(ユーザー列挙対策)で、該当ユーザーが
        存在しない場合・クールダウン中の場合はすべてNoneを返すだけにする。
        呼び出し側は結果に関わらず同じ成功レスポンスを返すこと。
        """
        user = self.db.query(User).filter(User.email == email).one_or_none()
        if user is None:
            return None

        now = datetime.now(timezone.utc)
        if user.last_password_reset_email_sent_at is not None:
            elapsed = (now - user.last_password_reset_email_sent_at).total_seconds()
            if elapsed < settings.password_reset_email_resend_cooldown_seconds:
                return None

        token = create_password_reset_token(user.id, user.token_version)
        user.last_password_reset_email_sent_at = now
        self.db.add(user)
        return user, token

    def reset_password(self, user_id, token_version: int | None, new_password: str) -> User:
        """トークンのtv(token_version)が現在のユーザーのtoken_versionと一致する
        場合のみパスワードを更新する。一致しない場合は、既にこのトークンで
        リセット済み、または他の理由でセッションが無効化された後(=使い捨て
        トークンの再利用)と判断しInvalidResetTokenErrorにする。

        更新成功時は token_version をさらに1つ進め、発行済みの全アクセス
        トークン・この時使ったリセットトークン自体を無効化する
        (＝パスワード変更後、他の端末は自動的にログアウトされる)。
        """
        user = self.db.get(User, user_id)
        if user is None:
            raise InvalidResetTokenError("トークンが無効です")

        if token_version != user.token_version:
            raise InvalidResetTokenError("このリンクは既に使用済み、または無効です")

        user.hashed_password = hash_password(new_password)
        user.token_version += 1
        self.db.add(user)

        # パスワード変更前に発行されたリフレッシュトークンも道連れで無効化する
        RefreshTokenService(self.db).revoke_all_for_user(user.id)

        return user
