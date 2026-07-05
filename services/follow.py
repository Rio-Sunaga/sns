"""フォロー機能のサービス層。"""
import uuid

from sqlalchemy.orm import Session

from models import Follow, User


class CannotFollowSelfError(Exception):
    pass


class FollowService:
    def __init__(self, db: Session):
        self.db = db

    def follow(self, follower: User, followed_id: uuid.UUID) -> Follow:
        if follower.id == followed_id:
            raise CannotFollowSelfError("自分自身をフォローすることはできません")

        existing = (
            self.db.query(Follow)
            .filter(Follow.follower_id == follower.id, Follow.followed_id == followed_id)
            .one_or_none()
        )
        if existing is not None:
            return existing  # 冪等(すでにフォロー済みならそのまま返す)

        follow = Follow(follower_id=follower.id, followed_id=followed_id)
        self.db.add(follow)
        self.db.flush()
        return follow

    def unfollow(self, follower: User, followed_id: uuid.UUID) -> None:
        existing = (
            self.db.query(Follow)
            .filter(Follow.follower_id == follower.id, Follow.followed_id == followed_id)
            .one_or_none()
        )
        if existing is not None:
            self.db.delete(existing)
