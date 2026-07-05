"""タイムライン取得のサービス層。

- 趣味カテゴリ別タイムライン: 特定カテゴリがついた投稿を新着順で返す
- フォロー中タイムライン: 自分がフォローしているユーザーの投稿を新着順で返す
- どちらも trust_score が制限しきい値以下(インプレゾンビ対策で制限中)の
  ユーザーの投稿は除外する
- カーソルベースのページネーション(created_at, id の組み合わせ)

注意(既知の制約・将来の最適化ポイント):
  投稿ごとのfavorite数・評価数は、この実装では選択的eager load
  (selectinload)したリレーションをPython側でカウントしている。
  MVPの投稿数・ページサイズ(数十件)では問題にならないが、
  1投稿あたりのfavorite/rating件数が数千〜になってきたら、
  集計をSQL側のCOUNTクエリに切り替えるべき。
"""
import uuid

from sqlalchemy import tuple_
from sqlalchemy.orm import Session, selectinload

from models import Follow, HobbyCategory, Post, PostCategory, User
from services.pagination import decode_cursor, encode_cursor
from services.trust_score import RESTRICTION_THRESHOLD

DEFAULT_PAGE_SIZE = 20


class CategoryNotFoundError(Exception):
    pass


class TimelineService:
    def __init__(self, db: Session):
        self.db = db

    def _base_query(self):
        return self.db.query(Post).options(
            selectinload(Post.author),
            selectinload(Post.images),
            selectinload(Post.categories).selectinload(PostCategory.category),
            selectinload(Post.favorited_by),
            selectinload(Post.ratings),
        )

    def _apply_cursor(self, query, cursor: str | None):
        if cursor is None:
            return query
        created_at, post_id = decode_cursor(cursor)
        return query.filter(tuple_(Post.created_at, Post.id) < (created_at, post_id))

    def _exclude_restricted_authors(self, query):
        # trust_score <= RESTRICTION_THRESHOLD のユーザーの投稿は露出させない
        return query.join(User, User.id == Post.user_id).filter(
            User.trust_score > RESTRICTION_THRESHOLD
        )

    def _paginate(self, query, page_size: int) -> tuple[list[Post], str | None]:
        posts = (
            query.order_by(Post.created_at.desc(), Post.id.desc()).limit(page_size + 1).all()
        )
        has_more = len(posts) > page_size
        posts = posts[:page_size]
        next_cursor = encode_cursor(posts[-1].created_at, posts[-1].id) if has_more and posts else None
        return posts, next_cursor

    def get_category_timeline(
        self, category_slug: str, cursor: str | None = None, page_size: int = DEFAULT_PAGE_SIZE
    ) -> tuple[list[Post], str | None]:
        category = (
            self.db.query(HobbyCategory).filter(HobbyCategory.slug == category_slug).one_or_none()
        )
        if category is None:
            raise CategoryNotFoundError(f"カテゴリ '{category_slug}' が見つかりません")

        query = (
            self._base_query()
            .join(PostCategory, PostCategory.post_id == Post.id)
            .filter(PostCategory.category_id == category.id)
        )
        query = self._exclude_restricted_authors(query)
        query = self._apply_cursor(query, cursor)
        return self._paginate(query, page_size)

    def get_following_timeline(
        self, current_user: User, cursor: str | None = None, page_size: int = DEFAULT_PAGE_SIZE
    ) -> tuple[list[Post], str | None]:
        query = (
            self._base_query()
            .join(Follow, Follow.followed_id == Post.user_id)
            .filter(Follow.follower_id == current_user.id)
        )
        query = self._exclude_restricted_authors(query)
        query = self._apply_cursor(query, cursor)
        return self._paginate(query, page_size)


def to_feed_item_dict(post: Post) -> dict:
    """PostオブジェクトをPostFeedItem用のdictに変換するヘルパー。"""
    return {
        "id": post.id,
        "author": post.author,
        "content": post.content,
        "image_urls": [img.image_url for img in sorted(post.images, key=lambda i: i.position)],
        "category_slugs": [pc.category.slug for pc in post.categories],
        "favorite_count": len(post.favorited_by),
        "high_rating_count": sum(1 for r in post.ratings if r.value is True),
        "low_rating_count": sum(1 for r in post.ratings if r.value is False),
        "created_at": post.created_at,
    }
