"""
通報機能のサービス層。

ルール:
- 1ユーザーが同じ投稿を通報できるのは1回まで(uq_reporter_post_report)
- 異なるREPORT_THRESHOLD人以上から通報された投稿は、投稿者のtrust_scoreに
  -2を適用する(1投稿につき1回のみ。Post.report_penalty_appliedで二重適用防止)
"""
from sqlalchemy.orm import Session

from models import REPORT_THRESHOLD, Post, Report, User
from services.trust_score import TrustScoreService


class AlreadyReportedError(Exception):
    """同じユーザーが同じ投稿を既に通報している場合に送出する。"""


class ReportService:
    def __init__(self, db: Session):
        self.db = db
        self.trust_score_service = TrustScoreService(db)

    def submit_report(self, post: Post, reporter: User, reason: str | None = None) -> Report:
        existing = (
            self.db.query(Report)
            .filter(Report.reporter_id == reporter.id, Report.post_id == post.id)
            .one_or_none()
        )
        if existing is not None:
            raise AlreadyReportedError("この投稿は既に通報済みです")

        report = Report(reporter_id=reporter.id, post_id=post.id, reason=reason)
        self.db.add(report)
        self.db.flush()  # report_countを正しく数えるために反映しておく

        self._check_and_apply_penalty(post)

        return report

    def _check_and_apply_penalty(self, post: Post) -> None:
        if post.report_penalty_applied:
            return  # 既にペナルティ適用済み(二重適用防止)

        distinct_reporter_count = (
            self.db.query(Report.reporter_id).filter(Report.post_id == post.id).distinct().count()
        )

        if distinct_reporter_count >= REPORT_THRESHOLD:
            self.trust_score_service.on_reported(post.author)
            post.report_penalty_applied = True
            self.db.add(post)
