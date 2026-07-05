"""お気に入り(favorite)機能のサービス層。

favoriteはデフォルトで公開(is_public=True)にすることで、
「他人のお気に入りが見られる」という差別化ポイントを実現する。
"""
from sqlalchemy.orm import Session

from models import Favorite, Post, User


class FavoriteService:
    def __init__(self, db: Session):
        self.db = db

    def set_favorite(self, user: User, post: Post, is_public: bool = True) -> Favorite:
        existing = (
            self.db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.post_id == post.id)
            .one_or_none()
        )
        if existing is not None:
            existing.is_public = is_public
            self.db.add(existing)
            return existing

        favorite = Favorite(user_id=user.id, post_id=post.id, is_public=is_public)
        self.db.add(favorite)
        self.db.flush()
        return favorite

    def remove_favorite(self, user: User, post: Post) -> None:
        existing = (
            self.db.query(Favorite)
            .filter(Favorite.user_id == user.id, Favorite.post_id == post.id)
            .one_or_none()
        )
        if existing is not None:
            self.db.delete(existing)
