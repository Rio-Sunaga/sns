"""アプリ全体の設定。環境変数から読み込む(.envファイル対応)。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://user:password@localhost:5432/sns_db"

    secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"

    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30

    email_verification_token_expire_minutes: int = 1440
    verification_email_resend_cooldown_seconds: int = 60
    password_reset_token_expire_minutes: int = 30
    password_reset_email_resend_cooldown_seconds: int = 60

    email_backend: str = "smtp"

    smtp_host: str = "smtp.example.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    sendgrid_api_key: str = ""

    mail_from: str = "noreply@example.com"
    mail_from_name: str = "趣味コミュニティSNS"

    frontend_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"

    new_account_age_days: int = 7
    new_account_post_limit_per_day: int = 20

    upload_dir: str = "uploads"
    max_avatar_size_mb: int = 5

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url


settings = Settings()
