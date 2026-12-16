"""홈 날씨 한마디 API (docs/api.md "홈 날씨")."""

from fastapi import APIRouter, Query

from app.services import weather as weather_service

router = APIRouter()


@router.get("/weather")
def weather(code: int = Query(ge=0, le=99), temp: float = Query(ge=-40, le=50)):
    return weather_service.today(code, temp)
