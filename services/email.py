"""メール送信サービス。

設計方針:
- EmailBackend という共通インターフェースを用意し、SMTP/SendGridなど
  送信手段の違いを吸収する。config.py の EMAIL_BACKEND (smtp | sendgrid)
  を切り替えるだけでバックエンドを変更できる。
- 送信はAPIレスポンスをブロックしないよう、呼び出し側で
  FastAPIのBackgroundTasksに積んで非同期的に実行する想定。
"""
import logging
import smtplib
from abc import ABC, abstractmethod
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

from config import settings

logger = logging.getLogger(__name__)


class EmailSendError(Exception):
    pass


class EmailBackend(ABC):
    @abstractmethod
    def send(self, to: str, subject: str, body_text: str, body_html: str | None) -> None: ...


class SMTPEmailBackend(EmailBackend):
    def send(self, to: str, subject: str, body_text: str, body_html: str | None) -> None:
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = f"{settings.mail_from_name} <{settings.mail_from}>"
        message["To"] = to

        message.attach(MIMEText(body_text, "plain", "utf-8"))
        if body_html:
            message.attach(MIMEText(body_html, "html", "utf-8"))

        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_username:
                    server.login(settings.smtp_username, settings.smtp_password)
                server.sendmail(settings.mail_from, [to], message.as_string())
        except Exception as e:
            raise EmailSendError(str(e)) from e


class SendGridEmailBackend(EmailBackend):
    """SendGridのWeb API(v3)を直接HTTPで呼び出す実装。
    公式SDK(sendgrid パッケージ)を追加しなくても requests だけで動く。
    """

    API_URL = "https://api.sendgrid.com/v3/mail/send"

    def send(self, to: str, subject: str, body_text: str, body_html: str | None) -> None:
        content = [{"type": "text/plain", "value": body_text}]
        if body_html:
            content.append({"type": "text/html", "value": body_html})

        payload = {
            "personalizations": [{"to": [{"email": to}]}],
            "from": {"email": settings.mail_from, "name": settings.mail_from_name},
            "subject": subject,
            "content": content,
        }
        headers = {
            "Authorization": f"Bearer {settings.sendgrid_api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = requests.post(self.API_URL, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
        except requests.RequestException as e:
            raise EmailSendError(str(e)) from e


def _get_backend() -> EmailBackend:
    if settings.email_backend == "sendgrid":
        return SendGridEmailBackend()
    return SMTPEmailBackend()


def send_email(to: str, subject: str, body_text: str, body_html: str | None = None) -> None:
    """設定されたバックエンド経由でメールを送信する。
    失敗した場合はログに残した上でEmailSendErrorを投げる
    (呼び出し側で握りつぶすかどうか判断する)。
    """
    try:
        _get_backend().send(to, subject, body_text, body_html)
        print(f"[mail] 送信成功: to={to} subject={subject} backend={settings.email_backend}")
    except EmailSendError:
        logger.exception("メール送信に失敗しました: to=%s subject=%s backend=%s", to, subject, settings.email_backend)
        print(f"[mail] 送信失敗: to={to} backend={settings.email_backend}")
        raise


def send_verification_email(to: str, token: str) -> None:
    verify_url = f"{settings.api_base_url}/auth/verify-email/{token}"

    subject = "【趣味コミュニティSNS】メールアドレスの確認"
    body_text = (
        "ご登録ありがとうございます。\n\n"
        "以下のリンクをクリックして、メールアドレスの確認を完了してください。\n"
        f"{verify_url}\n\n"
        "このリンクの有効期限が切れている場合は、確認メールの再送信をお試しください。"
    )
    body_html = (
        f"<p>ご登録ありがとうございます。</p>"
        f"<p>以下のリンクをクリックして、メールアドレスの確認を完了してください。</p>"
        f'<p><a href="{verify_url}">{verify_url}</a></p>'
        f"<p>このリンクの有効期限が切れている場合は、確認メールの再送信をお試しください。</p>"
    )

    send_email(to, subject, body_text, body_html)


def send_password_reset_email(to: str, token: str) -> None:
    reset_url = f"{settings.frontend_base_url}/reset-password/{token}"

    subject = "【趣味コミュニティSNS】パスワード再設定のご案内"
    body_text = (
        "パスワード再設定のリクエストを受け付けました。\n\n"
        "以下のリンクから新しいパスワードを設定してください。\n"
        f"{reset_url}\n\n"
        "このリンクの有効期限が切れている場合は、再度パスワード再設定をお申し込みください。\n"
        "心当たりがない場合は、このメールを無視してください。"
    )
    body_html = (
        f"<p>パスワード再設定のリクエストを受け付けました。</p>"
        f"<p>以下のリンクから新しいパスワードを設定してください。</p>"
        f'<p><a href="{reset_url}">{reset_url}</a></p>'
        f"<p>このリンクの有効期限が切れている場合は、再度パスワード再設定をお申し込みください。</p>"
        f"<p>心当たりがない場合は、このメールを無視してください。</p>"
    )

    send_email(to, subject, body_text, body_html)
