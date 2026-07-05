"""サインアップ/ログイン/メール認証/パスワードリセットのエンドポイント。"""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import User
from schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SignUpRequest,
    TokenResponse,
    UserRead,
)
from security import (
    TOKEN_TYPE_EMAIL_VERIFICATION,
    TOKEN_TYPE_PASSWORD_RESET,
    InvalidTokenError,
    create_access_token,
    decode_token,
    get_user_id_from_payload,
)
from services.auth import (
    AuthService,
    EmailNotVerifiedError,
    InvalidCredentialsError,
    InvalidResetTokenError,
    UsernameAlreadyTakenError,
)
from services.email import EmailSendError, send_password_reset_email, send_verification_email
from services.refresh_token import (
    InvalidRefreshTokenError,
    RefreshTokenReuseDetectedError,
    RefreshTokenService,
)
from services.trust_score import TrustScoreService

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


def _send_verification_email_safely(email: str, token: str) -> None:
    """BackgroundTasksから呼ばれる。失敗してもリクエスト自体は既に返却済みなので、
    ここでは例外を飲み込みログに残すだけにする(再送UIは別途用意する想定)。

    [開発用] メール送信に失敗した場合、動作確認ができるようトークン自体を
    ターミナルに表示する。本番環境ではこの分岐は削除するか、
    ログレベルを上げて出力しないようにすること。
    """
    try:
        send_verification_email(email, token)
    except EmailSendError:
        logger.error("確認メールの送信に失敗しました: %s", email)
        print(f"\n[開発用] {email} 宛のメール認証トークン:\n{token}\n")
        print(f"[開発用] 確認コマンド例:\ncurl -X POST http://localhost:8000/auth/verify-email/{token}\n")


def _send_password_reset_email_safely(email: str, token: str) -> None:
    try:
        send_password_reset_email(email, token)
    except EmailSendError:
        logger.error("パスワードリセットメールの送信に失敗しました: %s", email)


@router.post("/signup", status_code=status.HTTP_202_ACCEPTED)
def sign_up(payload: SignUpRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """アカウント作成。

    メールアドレスのユーザー列挙を防ぐため、既に登録済みのメールアドレスで
    リクエストされた場合もアカウントは作成せず、常に同じ成功メッセージを返す。
    (ユーザー名の重複は公開情報のため、これまで通り明示的にエラーを返す)
    """
    service = AuthService(db)
    try:
        result = service.sign_up(
            email=payload.email,
            username=payload.username,
            password=payload.password,
            display_name=payload.display_name,
        )
    except UsernameAlreadyTakenError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))

    db.commit()

    if result is not None:
        user, verification_token = result
        background_tasks.add_task(_send_verification_email_safely, user.email, verification_token)

    return {"message": "確認メールを送信しました(このメールアドレスが未登録の場合)"}


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)):
    """今ログインしているユーザー自身の情報を返す。"""
    return current_user


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    service = AuthService(db)
    try:
        user = service.authenticate(payload.email, payload.password)
    except InvalidCredentialsError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    except EmailNotVerifiedError as e:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{e} 確認メールを再送信するには /auth/resend-verification を利用してください",
        )

    access_token = create_access_token(user.id, user.token_version)
    _, refresh_token = RefreshTokenService(db).issue(user)

    db.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    """アクセストークンの有効期限が切れた際、リフレッシュトークンを使って
    新しいアクセストークン+リフレッシュトークンのペアを発行し直す
    (ローテーション方式。渡されたリフレッシュトークンは無効化される)。
    """
    service = RefreshTokenService(db)
    try:
        user, _, new_refresh_token = service.rotate(payload.refresh_token)
    except RefreshTokenReuseDetectedError:
        db.commit()  # 全セッション無効化を確定させる
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="不審な利用を検知したため、全てのセッションを無効化しました。再度ログインしてください",
        )
    except InvalidRefreshTokenError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))

    access_token = create_access_token(user.id, user.token_version)
    db.commit()
    return TokenResponse(access_token=access_token, refresh_token=new_refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: LogoutRequest, db: Session = Depends(get_db)):
    """提示された1つのリフレッシュトークンだけを無効化する(そのデバイスのみログアウト)。"""
    RefreshTokenService(db).revoke(payload.refresh_token)
    db.commit()


@router.post("/verify-email/{token}", response_model=UserRead)
def verify_email(token: str, db: Session = Depends(get_db)):
    try:
        payload = decode_token(token, expected_type=TOKEN_TYPE_EMAIL_VERIFICATION)
        user_id = get_user_id_from_payload(payload)
    except InvalidTokenError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ユーザーが見つかりません")

    TrustScoreService(db).on_email_verified(user)
    db.commit()
    db.refresh(user)
    return user


_VERIFY_PAGE_STYLE = (
    "font-family: -apple-system, sans-serif; background:#14101B; color:#F1E9F0;"
    "display:flex; align-items:center; justify-content:center; height:100vh; margin:0; text-align:center;"
)


@router.get("/verify-email/{token}", response_class=HTMLResponse)
def verify_email_via_link(token: str, db: Session = Depends(get_db)):
    """メール内のリンクをそのままクリックした時に開くページ(GET)。
    ブラウザのリンククリックはGETリクエストになるため、API本体(POST)とは別に用意している。
    """
    try:
        payload = decode_token(token, expected_type=TOKEN_TYPE_EMAIL_VERIFICATION)
        user_id = get_user_id_from_payload(payload)
    except InvalidTokenError:
        return HTMLResponse(
            f'<body style="{_VERIFY_PAGE_STYLE}"><div>'
            "<h1>This link is invalid or has expired</h1>"
            '<p>Please request a new confirmation email and try again.</p>'
            "</div></body>",
            status_code=400,
        )

    user = db.get(User, user_id)
    if user is None:
        return HTMLResponse(
            f'<body style="{_VERIFY_PAGE_STYLE}"><div><h1>We couldn\'t find that account</h1></div></body>',
            status_code=404,
        )

    TrustScoreService(db).on_email_verified(user)
    db.commit()

    return HTMLResponse(
        f'<body style="{_VERIFY_PAGE_STYLE}"><div>'
        "<h1>Email verified</h1>"
        "<p>You can close this tab and log in to Nightcap.</p>"
        "</div></body>"
    )


@router.post("/resend-verification", status_code=status.HTTP_202_ACCEPTED)
def resend_verification(
    payload: ResendVerificationRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """確認メールの再送信。

    ユーザー列挙攻撃を防ぐため、メールアドレスが未登録・認証済み・
    クールダウン中のいずれであっても、常に同じ成功メッセージを返す。
    実際に送信されたかどうかはレスポンスからは判別できない。
    """
    service = AuthService(db)
    result = service.request_email_verification(payload.email)

    db.commit()

    if result is not None:
        user, token = result
        background_tasks.add_task(_send_verification_email_safely, user.email, token)

    return {"message": "登録されているメールアドレスの場合、確認メールを送信しました"}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(
    payload: ForgotPasswordRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """パスワードリセットメールの送信リクエスト。

    確認メール再送信と同様、ユーザー列挙攻撃を防ぐため、メールアドレスの
    存在有無・クールダウン中かどうかに関わらず常に同じ成功メッセージを返す。
    """
    service = AuthService(db)
    result = service.request_password_reset(payload.email)

    db.commit()

    if result is not None:
        user, token = result
        background_tasks.add_task(_send_password_reset_email_safely, user.email, token)

    return {"message": "登録されているメールアドレスの場合、パスワード再設定用のメールを送信しました"}


@router.post("/reset-password", status_code=status.HTTP_200_OK)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    """メール内のリンクを踏んだ後、新しいパスワードを設定する。

    成功するとtoken_versionが進み、以前発行された全てのアクセストークンと
    このリセットトークン自体が無効になる(=他の端末は自動ログアウトされる)。
    """
    try:
        token_payload = decode_token(payload.token, expected_type=TOKEN_TYPE_PASSWORD_RESET)
        user_id = get_user_id_from_payload(token_payload)
    except InvalidTokenError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    try:
        AuthService(db).reset_password(
            user_id=user_id,
            token_version=token_payload.get("tv"),
            new_password=payload.new_password,
        )
    except InvalidResetTokenError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    db.commit()
    return {"message": "パスワードを再設定しました。新しいパスワードでログインしてください"}
