"""
trust_score 更新用のサービス層。

イベントと変動量:
- email_verified      : +5  (メール認証完了時、1回だけ)
- reported            : -2  (異なるREPORT_THRESHOLD人以上から通報された投稿1件につき)
- abusive_content     : -2  (誹謗中傷発言と判定された時)
- low_rating_penalty  : -1  (低評価が累計1000件たまるごと)

trust_score <= RESTRICTION_THRESHOLD になったユーザーは「制限対象」として扱う。
"""
from sqlalchemy import update
from sqlalchemy.orm import Session

from models import TrustScoreLog, User

DELTA_EMAIL_VERIFIED = 5
DELTA_REPORTED = -2
DELTA_ABUSIVE_CONTENT = -2
DELTA_LOW_RATING_PENALTY = -1
LOW_RATING_THRESHOLD_STEP = 1000
RESTRICTION_THRESHOLD = -10


class TrustScoreService:
    def __init__(self, db: Session):
        self.db = db

    def _apply_delta(self, user: User, event_type: str, delta: int) -> None:
        user.trust_score += delta
        self.db.add(TrustScoreLog(user_id=user.id, event_type=event_type, delta=delta))
        self.db.add(user)

    def on_email_verified(self, user: User) -> None:
        if user.is_verified:
            return
        user.is_verified = True
        self._apply_delta(user, "email_verified", DELTA_EMAIL_VERIFIED)

    def on_reported(self, target_user: User) -> None:
        """通報の閾値を満たした時に呼ぶ(閾値判定自体はReportServiceが行う)。"""
        self._apply_delta(target_user, "reported", DELTA_REPORTED)

    def on_abusive_content_detected(self, target_user: User) -> None:
        self._apply_delta(target_user, "abusive_content", DELTA_ABUSIVE_CONTENT)

    def increment_low_rating_count_and_check(self, author: User, amount: int = 1) -> None:
        old_count = author.low_rating_count
        new_count = old_count + amount

        self.db.execute(
            update(User).where(User.id == author.id).values(low_rating_count=User.low_rating_count + amount)
        )
        author.low_rating_count = new_count

        crossed_steps = (new_count // LOW_RATING_THRESHOLD_STEP) - (old_count // LOW_RATING_THRESHOLD_STEP)
        for _ in range(crossed_steps):
            self._apply_delta(author, "low_rating_penalty", DELTA_LOW_RATING_PENALTY)

    def decrement_low_rating_count(self, author: User, amount: int = 1) -> None:
        new_count = max(0, author.low_rating_count - amount)
        self.db.execute(update(User).where(User.id == author.id).values(low_rating_count=new_count))
        author.low_rating_count = new_count
        # 注意: 閾値を下回ってもtrust_scoreの減点は戻さない方針

    @staticmethod
    def is_restricted(user: User) -> bool:
        return user.trust_score <= RESTRICTION_THRESHOLD
