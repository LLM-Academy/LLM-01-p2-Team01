import os
from pathlib import Path

import psycopg
from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from app.routers import chat as chat_router
from app.routers import me as me_router
from app.routers import nopo as nopo_router
from app.routers import weather as weather_router

app = FastAPI(title="오늘의 노포")
api = APIRouter(prefix="/api")


@api.get("/health")
def health():
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5) as conn:
            conn.execute("select 1")
        db = "ok"
    except Exception:
        db = "error"
    return {"status": "ok", "db": db}


api.include_router(nopo_router.router)
api.include_router(chat_router.router)
api.include_router(me_router.router)
api.include_router(weather_router.router)
app.include_router(api)

# 빌드된 React 화면(Dockerfile이 static/에 복사)을 같은 주소에서 서빙한다
# shortcut: /nopo/1 같은 화면 경로 새로고침은 404, React Router를 쓰기 시작하면 index.html 폴백 추가
static = Path(__file__).resolve().parent.parent / "static"
if static.is_dir():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
