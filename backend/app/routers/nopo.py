"""노포 목록·한 곳 API (docs/api.md "노포")."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query, Response

from app.services import nopo as nopo_service

router = APIRouter()


@router.get("/nopo")
def list_nopo(
    district: str | None = None,
    dong: str | None = None,
    category: str | None = None,
    tag: list[str] = Query(default=[]),
    near: Literal["daejeon_station", "sungsimdang", "ballpark"] | None = None,
    max_walk: int | None = Query(default=None, ge=0),
):
    return nopo_service.list_nopo(district, dong, category, tag, near, max_walk)


@router.get("/nopo/{nopo_id}")
def get_nopo(nopo_id: int):
    found = nopo_service.get_nopo(nopo_id)
    if found is None:
        raise HTTPException(status_code=404, detail="노포를 찾을 수 없습니다")
    return found


@router.get("/nopo/{nopo_id}/photos")
def list_photos(nopo_id: int):
    """이용자들이 도감에 올린 이 집 사진 목록. 로그인 없이도 보인다."""
    return nopo_service.list_photos(nopo_id)


@router.get("/nopo/{nopo_id}/photos/{kind}")
def get_latest_photo(nopo_id: int, kind: Literal["out", "menu"]):
    """이용자가 도감에 올린 사진 중 가장 최근 것. 로그인 없이도 보인다."""
    return get_photo(nopo_id, kind, 0)


@router.get("/nopo/{nopo_id}/photos/{kind}/{n}")
def get_photo(nopo_id: int, kind: Literal["out", "menu"], n: int = Path(ge=0, lt=nopo_service.MAX_PHOTOS)):
    """이용자가 도감에 올린 사진 중 n번째로 최근 것 (0 = 가장 최근). 로그인 없이도 보인다."""
    found = nopo_service.get_photo(nopo_id, kind, n)
    if found is None:
        raise HTTPException(status_code=404)
    image, mime = found
    return Response(image, media_type=mime, headers={"Cache-Control": "public, max-age=3600"})
