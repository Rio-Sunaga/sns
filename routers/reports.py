"""通報のエンドポイント。"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database import get_db
from deps import get_current_user
from models import Post, User
from schemas.report import ReportCreate, ReportRead
from services.report import AlreadyReportedError, ReportService

router = APIRouter(prefix="/posts/{post_id}/reports", tags=["reports"])


@router.post("", response_model=ReportRead, status_code=status.HTTP_201_CREATED)
def report_post(
    post_id: uuid.UUID,
    payload: ReportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="投稿が見つかりません")

    service = ReportService(db)
    try:
        report = service.submit_report(post, current_user, payload.reason)
    except AlreadyReportedError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="この投稿は既に通報済みです")

    db.commit()
    db.refresh(report)
    return report
