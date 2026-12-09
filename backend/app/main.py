import os
from pathlib import Path

import psycopg
from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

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


app.include_router(api)

# 빌드된 React 화면(Dockerfile이 static/에 복사)을 같은 주소에서 서빙한다
# shortcut: /nopo/1 같은 화면 경로 새로고침은 404, React Router를 쓰기 시작하면 index.html 폴백 추가
static = Path(__file__).resolve().parent.parent / "static"
if static.is_dir():
    app.mount("/", StaticFiles(directory=static, html=True), name="static")
