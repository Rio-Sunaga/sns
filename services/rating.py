"""
高評価/低評価(Rating)のサービス層。

ルール:
- 1ユーザー1投稿につき評価は1件(value: True=高評価 / False=低評価 / None=撤回済み)
- 低評価を撤回してから LOW_RATING_COOLDOWN_DAYS 日間は、同じ投稿に
  再度低評価をつけられない(評価の連打・嫌がらせ防止)
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from models import LOW_RATING_COOLDOWN_DAYS, Post, Rating, User
from services.trust_score import TrustScoreService


class RatingCooldownError(Exception):
    """低評価のクールダウン期間中に再度低評価をつけようとした時に送出する。"""

    def __init__(self, cooldown_until: datetime):
        self.cooldown_until = cooldown_until
        super().__init__(f"低評価はクールダウン中です(解除: {cooldown_until.isoformat()})")


class RatingService:
    def __init__(self, db: Session):
        self.db = db
        self.trust_score_service = TrustScoreService(db)

    def _get_existing(self, post: Post, rater: User) -> Rating | None:
        return (
            self.db.query(Rating)
            .filter(Rating.user_id == rater.id, Rating.post_id == post.id)
            .one_or_none()
        )

    def rate_post(self, post: Post, rater: User, value: bool) -> Rating:
        """value=True: 高評価をつける, value=False: 低評価をつける"""
        existing = self._get_existing(post, rater)
        now = datetime.now(timezone.utc)

        if existing is None:
            rating = Rating(user_id=rater.id, post_id=post.id, value=value)
            self.db.add(rating)
            if value is False:
                self.trust_score_service.increment_low_rating_count_and_check(post.author)
            return rating

        if existing.value is value:
            return existing  # 変化なし

        if value is False:
            # 低評価をつけようとしている -> クールダウンチェック
            if existing.negative_removed_at is not None:
                cooldown_until = existing.negative_removed_at + timedelta(days=LOW_RATING_COOLDOWN_DAYS)
                if now < cooldown_until:
                    raise RatingCooldownError(cooldown_until)
            existing.value = False
            self.db.add(existing)
            self.trust_score_service.increment_low_rating_count_and_check(post.author)
            return existing

        # value is True (高評価にする、または撤回状態から高評価にする)
        was_negative = existing.value is False
        existing.value = True
        if was_negative:
            existing.negative_removed_at = now
            self.trust_score_service.decrement_low_rating_count(post.author)
        self.db.add(existing)
        return existing

    def retract_rating(self, post: Post, rater: User) -> None:
        """評価を撤回する(value=Noneにする)。"""
        existing = self._get_existing(post, rater)
        if existing is None or existing.value is None:
            return

        was_negative = existing.value is False
        existing.value = None
        if was_negative:
            existing.negative_removed_at = datetime.now(timezone.utc)
            self.trust_score_service.decrement_low_rating_count(post.author)
        self.db.add(existing)
