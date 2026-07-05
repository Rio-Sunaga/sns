"""アプリ全体の設定。環境変数から読み込む(.envファイル対応)。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://user:password@localhost:5432/sns_db"

    secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"

    # リフレッシュトークンを導入したため、アクセストークンは短命にする
    # (漏洩時の被害を小さくするため。以前は60*24分=1日だった)
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    email_verification_token_expire_minutes: int = 60 * 24  # 1日
    verification_email_resend_cooldown_seconds: int = 60
    password_reset_token_expire_minutes: int = 30
    password_reset_email_resend_cooldown_seconds: int = 60

    # メール送信バックエンド: "smtp" または "sendgrid"
    email_backend: str = "smtp"

    # SMTP設定(email_backend="smtp"の場合に使用)
    smtp_host: str = "smtp.example.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    # SendGrid設定(email_backend="sendgrid"の場合に使用)
    sendgrid_api_key: str = ""

    mail_from: str = "noreply@example.com"
    mail_from_name: str = "趣味コミュニティSNS"

    # メール本文中の認証リンクの組み立てに使うフロントエンドのベースURL
    frontend_base_url: str = "http://localhost:3000"
    # バックエンドAPI自体のベースURL(メール認証リンクを直接APIに向ける場合に使用)
    api_base_url: str = "http://localhost:8000"

    # 新規アカウントの投稿頻度制限(インプレゾンビ対策の土台)
    new_account_age_days: int = 7  # アカウント作成から何日間を「新規」とみなすか
    new_account_post_limit_per_day: int = 20

    # プロフィール画像のアップロード(ローカルディスク保存)
    upload_dir: str = "uploads"
    max_avatar_size_mb: int = 5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
