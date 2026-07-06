"""FastAPIエントリーポイント。"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from config import settings
from routers import auth, categories, favorites, follows, posts, ratings, reports, timeline, users

app = FastAPI(title="趣味コミュニティ型SNS API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(os.path.join(settings.upload_dir, "avatars"), exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(users.router)
app.include_router(posts.router)
app.include_router(ratings.router)
app.include_router(reports.router)
app.include_router(favorites.router)
app.include_router(follows.router)
app.include_router(timeline.router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/")
def serve_frontend():
    return FileResponse("frontend/index.html")