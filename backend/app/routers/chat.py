"""추천 챗봇 API (docs/api.md "추천 챗봇")."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.routers.me import optional_user
from app.services import chat as chat_service

router = APIRouter()


class ChatRequest(BaseModel):
    session_id: str | None = None
    mode: Literal["chat", "choice"] = "chat"
    message: str = ""
    option_id: str | None = None
    state: dict | None = None


@router.post("/chat")
def chat(req: ChatRequest, user_id: int | None = Depends(optional_user)):
    # 사용 기록(chat_log)은 표가 생기면 남긴다 (김채연 db/init/ 작업 대기)
    return chat_service.handle(req.model_dump(), user_id)
