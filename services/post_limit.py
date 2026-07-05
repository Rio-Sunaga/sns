"""投稿頻度制限のサービス層(インプレゾンビ対策)。

制限は2段構え:
1. trust_scoreが制限しきい値以下(-10以下)のユーザーは投稿そのものを禁止
2. アカウント作成から new_account_age_days 日以内の「新規アカウント」は、
   直近24時間の投稿数が new_account_post_limit_per_day を超えると投稿できない
   (量産アカウントによる無差別投稿を抑制する狙い)
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from config import settings
from models import Post, User
from services.trust_score import TrustScoreService


class PostingRestrictedError(Exception):
    """trust_scoreが低すぎて投稿が禁止されている場合。"""


class PostLimitExceededError(Exception):
    """新規アカウントの1日あたり投稿数上限に達した場合。"""

    def __init__(self, limit: int):
        self.limit = limit
        super().__init__(f"新規アカウントは1日{limit}件までしか投稿できません")


class PostLimitService:
    def __init__(self, db: Session):
        self.db = db

    def is_new_account(self, user: User) -> bool:
        age = datetime.now(timezone.utc) - user.created_at
        return age < timedelta(days=settings.new_account_age_days)

    def check_can_post(self, user: User) -> None:
        if TrustScoreService.is_restricted(user):
            raise PostingRestrictedError("trust_scoreが低いため、現在投稿が制限されています")

        if not self.is_new_account(user):
            return

        since = datetime.now(timezone.utc) - timedelta(hours=24)
        recent_post_count = (
            self.db.query(Post).filter(Post.user_id == user.id, Post.created_at >= since).count()
        )
        if recent_post_count >= settings.new_account_post_limit_per_day:
            raise PostLimitExceededError(settings.new_account_post_limit_per_day)
