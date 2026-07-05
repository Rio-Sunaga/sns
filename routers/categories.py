"""趣味カテゴリ一覧のエンドポイント(固定4カテゴリ)。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import HobbyCategory
from schemas.category import CategoryRead

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryRead])
def list_categories(db: Session = Depends(get_db)):
    return db.query(HobbyCategory).order_by(HobbyCategory.name).all()
