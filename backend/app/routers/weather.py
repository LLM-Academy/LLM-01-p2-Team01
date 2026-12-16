"""홈 날씨 한마디 API (docs/api.md "홈 날씨")."""

from fastapi import APIRouter

from app.services import weather as weather_service

router = APIRouter()


@router.get("/weather")
def weather():
    return weather_service.today()
