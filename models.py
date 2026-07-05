"""
趣味コミュニティ型SNS - SQLAlchemyモデル定義

trust_score のルール(仕様メモ):
- メール認証完了: +5
- 通報: 異なる複数ユーザーからの通報が一定数(REPORT_THRESHOLD)集まった投稿1件につき: -2
- 誹謗中傷発言と判定された: -2
- 低評価(Rating.value=False)が累計1000件たまるごとに: -1
- 合計trust_scoreが-10以下になったら、投稿の露出やアクション頻度を制限する(アプリ側ロジックで判定)

評価(Rating)のルール:
- 高評価/低評価はfavoriteとは独立した機能
- 低評価を撤回(取り消し)してから3日間は、同じ投稿に再度低評価をつけられない
  (LOW_RATING_COOLDOWN_DAYS で管理)
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def gen_uuid() -> uuid.UUID:
    return uuid.uuid4()


# --- 通報関連の定数 ---
REPORT_THRESHOLD = 100  # 異なる100人からの通報で-2を適用する
LOW_RATING_COOLDOWN_DAYS = 3


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    trust_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    low_rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_verification_email_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_password_reset_email_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # パスワードリセット等でアクセストークン/リセットトークンを一斉に無効化するための
    # バージョン番号。JWTに埋め込み、この値と食い違うトークンは拒否する。
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    posts: Mapped[list["Post"]] = relationship(back_populates="author", cascade="all, delete-orphan")
    favorites: Mapped[list["Favorite"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    ratings_given: Mapped[list["Rating"]] = relationship(back_populates="rater", cascade="all, delete-orphan")
    reports_made: Mapped[list["Report"]] = relationship(back_populates="reporter", cascade="all, delete-orphan")
    trust_score_logs: Mapped[list["TrustScoreLog"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    following: Mapped[list["Follow"]] = relationship(
        foreign_keys="Follow.follower_id", back_populates="follower", cascade="all, delete-orphan"
    )
    followers: Mapped[list["Follow"]] = relationship(
        foreign_keys="Follow.followed_id", back_populates="followed", cascade="all, delete-orphan"
    )


class HobbyCategory(Base):
    __tablename__ = "hobby_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    posts: Mapped[list["PostCategory"]] = relationship(back_populates="category")


FIXED_HOBBY_CATEGORIES = [
    {"name": "音楽", "slug": "music"},
    {"name": "ウイスキー", "slug": "whiskey"},
    {"name": "麻雀", "slug": "mahjong"},
    {"name": "動画鑑賞", "slug": "video"},
]


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    content: Mapped[str] = mapped_column(Text, nullable=False)

    # 通報の閾値ペナルティを既に適用したかどうか(二重ペナルティ防止)
    report_penalty_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    author: Mapped["User"] = relationship(back_populates="posts")
    categories: Mapped[list["PostCategory"]] = relationship(back_populates="post", cascade="all, delete-orphan")
    favorited_by: Mapped[list["Favorite"]] = relationship(back_populates="post", cascade="all, delete-orphan")
    ratings: Mapped[list["Rating"]] = relationship(back_populates="post", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship(back_populates="post", cascade="all, delete-orphan")
    images: Mapped[list["PostImage"]] = relationship(
        back_populates="post", cascade="all, delete-orphan", order_by="PostImage.position"
    )


class PostImage(Base):
    __tablename__ = "post_images"
    __table_args__ = (UniqueConstraint("post_id", "position", name="uq_post_image_position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), nullable=False, index=True)
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)  # 0〜3

    post: Mapped["Post"] = relationship(back_populates="images")


class PostCategory(Base):
    __tablename__ = "post_categories"
    __table_args__ = (UniqueConstraint("post_id", "category_id", name="uq_post_category"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), nullable=False, index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hobby_categories.id"), nullable=False, index=True)

    post: Mapped["Post"] = relationship(back_populates="categories")
    category: Mapped["HobbyCategory"] = relationship(back_populates="posts")


class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="uq_user_post_favorite"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), nullable=False, index=True)

    is_public: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="favorites")
    post: Mapped["Post"] = relationship(back_populates="favorited_by")


class Rating(Base):
    """投稿への高評価/低評価。favoriteとは独立した機能。

    value:
      True  = 高評価
      False = 低評価
      None  = 撤回済み(過去に評価したが取り消した状態)

    negative_removed_at:
      低評価(value=False)を撤回した日時。この日時から
      LOW_RATING_COOLDOWN_DAYS が経過するまでは、同じ投稿に
      再度低評価をつけられない。
    """

    __tablename__ = "ratings"
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="uq_user_post_rating"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), nullable=False, index=True)

    value: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    negative_removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    rater: Mapped["User"] = relationship(back_populates="ratings_given")
    post: Mapped["Post"] = relationship(back_populates="ratings")


class Report(Base):
    """投稿への通報。異なるREPORT_THRESHOLD人以上から通報された投稿は、
    投稿者のtrust_scoreに-2が適用される(1投稿につき1回のみ、
    Post.report_penalty_appliedで二重適用を防止)。
    """

    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("reporter_id", "post_id", name="uq_reporter_post_report"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    post_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("posts.id"), nullable=False, index=True)

    reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    reporter: Mapped["User"] = relationship(back_populates="reports_made")
    post: Mapped["Post"] = relationship(back_populates="reports")


class TrustScoreLog(Base):
    __tablename__ = "trust_score_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="trust_score_logs")


class RefreshToken(Base):
    """リフレッシュトークン。

    生の値はDBに保存せず、SHA-256ハッシュ(token_hash)のみ保存する
    (漏洩時の被害を抑えるため。ランダムな高エントロピー値なので、
    パスワードと違いbcryptのような低速ハッシュは不要)。

    ローテーション方式:
    - 使用するたびに古いトークンをrevoked_atで無効化し、新しいトークンを発行する
    - replaced_by_id で無効化チェーンをたどれるようにしておく
    - 既にrevoked_atが立っているトークンが再度使われた場合は「盗用の疑い」と
      判断し、そのユーザーの全リフレッシュトークンとアクセストークンを無効化する
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id"), nullable=True
    )

    user: Mapped["User"] = relationship(back_populates="refresh_tokens")


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("follower_id", "followed_id", name="uq_follower_followed"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=gen_uuid)
    follower_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    followed_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    follower: Mapped["User"] = relationship(foreign_keys=[follower_id], back_populates="following")
    followed: Mapped["User"] = relationship(foreign_keys=[followed_id], back_populates="followers")
