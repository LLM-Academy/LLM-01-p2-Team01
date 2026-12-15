"""마이페이지 API (docs/api.md "마이페이지").

로그인: 소셜 로그인(김지호)이 붙기 전까지는 로컬 테스트 로그인만 있다.
DEV_LOGIN=1 일 때만 /api/me/dev-login 이 열리고, 배포(Render)에는 이 값을 넣지 않는다.
로그인한 사용자는 서명한 쿠키(nopo_uid)로 구분한다. 소셜 로그인이 붙으면 같은 쿠키를 거기서 만든다.
"""

import hashlib
import hmac
import os
import secrets

from fastapi import APIRouter, Cookie, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from app.services import me as svc

router = APIRouter()

COOKIE = "nopo_uid"
# shortcut: SESSION_SECRET 이 없으면 켤 때마다 새로 만든다(서버를 다시 켜면 다시 로그인)
SECRET = (os.environ.get("SESSION_SECRET") or secrets.token_hex(32)).encode()
MIMES = {"image/jpeg", "image/png", "image/webp"}


def _sign(user_id: int) -> str:
    sig = hmac.new(SECRET, str(user_id).encode(), hashlib.sha256).hexdigest()[:32]
    return f"{user_id}.{sig}"


def _unsign(value: str | None) -> int | None:
    if not value or "." not in value:
        return None
    uid, sig = value.split(".", 1)
    if not uid.isdigit() or not hmac.compare_digest(_sign(int(uid)), value):
        return None
    return int(uid)


def optional_user(nopo_uid: str | None = Cookie(default=None)) -> int | None:
    return _unsign(nopo_uid)


def current_user(user_id: int | None = Depends(optional_user)) -> int:
    # DB에 다시 묻지 않는다(요청마다 연결 1번 아끼기). 탈퇴한 계정이면 /me 가 401을 준다
    if user_id is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    return user_id


def _login(response: Response, user_id: int):
    response.set_cookie(COOKIE, _sign(user_id), httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30)


# ---------- 로그인 ----------

@router.get("/auth/config")
def auth_config():
    """화면이 로그인 창에 '로컬 테스트 로그인'을 보일지."""
    return {"dev_login": os.environ.get("DEV_LOGIN") == "1"}


@router.get("/config")
def config():
    """화면이 카카오 지도를 띄울 JavaScript 키. 원래 브라우저에 보이는 키라 비밀이 아니고, 카카오 콘솔에 등록한 도메인에서만 동작한다."""
    return {"kakao_js_key": os.environ.get("KAKAO_JS_KEY") or None}


class DevLogin(BaseModel):
    nickname: str = Field(min_length=1, max_length=20)


@router.post("/me/dev-login")
def dev_login(body: DevLogin, response: Response):
    if os.environ.get("DEV_LOGIN") != "1":
        raise HTTPException(status_code=404)
    nickname = body.nickname.strip()
    # 같은 닉네임이면 같은 테스트 계정
    user_id = svc.get_or_create_user("kakao", f"dev:{nickname}", nickname)
    _login(response, user_id)
    return svc.get_me(user_id)


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


# ---------- 내 정보 ----------

def _me_or_401(user_id):
    found = svc.get_me(user_id)
    if found is None:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    return found


@router.get("/me")
def get_me(user_id: int = Depends(current_user)):
    return _me_or_401(user_id)


class Profile(BaseModel):
    nickname: str = Field(min_length=1, max_length=20)


@router.patch("/me")
def update_me(body: Profile, user_id: int = Depends(current_user)):
    nickname = body.nickname.strip()
    if not nickname:
        raise HTTPException(status_code=422, detail="닉네임을 적어 주세요")
    svc.set_nickname(user_id, nickname)
    return svc.get_me(user_id)


@router.delete("/me")
def delete_me(response: Response, user_id: int = Depends(current_user)):
    """탈퇴: 계정과 사진·취향·기록·찜·도감을 모두 지운다."""
    svc.delete_user(user_id)
    response.delete_cookie(COOKIE)
    return {"ok": True}


# ---------- 사진 ----------

@router.put("/me/avatar")
async def put_avatar(file: UploadFile = File(...), user_id: int = Depends(current_user)):
    if file.content_type not in MIMES:
        raise HTTPException(status_code=415, detail="JPG·PNG·WEBP 사진만 올릴 수 있어요")
    data = await file.read(svc.MAX_AVATAR + 1)
    if len(data) > svc.MAX_AVATAR:
        raise HTTPException(status_code=413, detail="사진이 너무 커요 (300KB까지)")
    svc.set_avatar(user_id, data, file.content_type)
    return svc.get_me(user_id)


@router.get("/me/avatar")
def get_avatar(user_id: int = Depends(current_user)):
    found = svc.get_avatar(user_id)
    if not found:
        raise HTTPException(status_code=404)
    image, mime = found
    return Response(image, media_type=mime, headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/me/avatar")
def delete_avatar(user_id: int = Depends(current_user)):
    svc.delete_avatar(user_id)
    return svc.get_me(user_id)


# ---------- 취향 설정 ----------

@router.get("/me/pref/options")
def pref_options():
    return svc.tag_options()


class Pref(BaseModel):
    tags: list[str] = Field(default=[], max_length=10)
    priority: list[str] = list(svc.PRIORITIES)
    areas: list[str] = Field(default=[], max_length=5)


@router.put("/me/pref")
def put_pref(body: Pref, user_id: int = Depends(current_user)):
    if sorted(body.priority) != sorted(svc.PRIORITIES):
        raise HTTPException(status_code=422, detail="priority 는 distance·price·likes 세 개를 순서대로")
    return svc.set_pref(user_id, body.tags, body.priority, body.areas)


# ---------- 찜·다녀온 곳(도감 카드) — api.md "찜·도감" 경로 그대로 ----------

@router.get("/favorites")
def favorites(user_id: int = Depends(current_user)):
    return svc.list_saved(user_id, "favorite")


@router.get("/cards")
def visited(user_id: int = Depends(current_user)):
    return svc.list_saved(user_id, "card")


def _toggle(user_id, table, nopo_id, on):
    result = svc.toggle(user_id, table, nopo_id, on)
    if result is None:
        raise HTTPException(status_code=404, detail="노포를 찾을 수 없습니다")
    return result


@router.post("/favorites/{nopo_id}")
def add_favorite(nopo_id: int, user_id: int = Depends(current_user)):
    return _toggle(user_id, "favorite", nopo_id, True)


@router.delete("/favorites/{nopo_id}")
def remove_favorite(nopo_id: int, user_id: int = Depends(current_user)):
    return _toggle(user_id, "favorite", nopo_id, False)


@router.post("/cards/{nopo_id}")
def add_visited(nopo_id: int, user_id: int = Depends(current_user)):
    return _toggle(user_id, "card", nopo_id, True)


@router.delete("/cards/{nopo_id}")
def remove_visited(nopo_id: int, user_id: int = Depends(current_user)):
    return _toggle(user_id, "card", nopo_id, False)


@router.get("/likes")
def likes(ids: list[int] = Query(default=[], max_length=50), user_id: int | None = Depends(optional_user)):
    """하트 옆 숫자. 로그인 없이도 볼 수 있다."""
    return svc.likes(ids, user_id)


# ---------- 추천 기록 ----------

class History(BaseModel):
    asked: str = Field(min_length=1, max_length=300)
    nopo_ids: list[int] = Field(min_length=1, max_length=10)


@router.get("/me/history")
def history(user_id: int = Depends(current_user)):
    return svc.list_history(user_id)


@router.post("/me/history")
def add_history(body: History, user_id: int = Depends(current_user)):
    return {"id": svc.add_history(user_id, body.asked, body.nopo_ids)}


@router.delete("/me/history")
def clear_history(history_id: int | None = Query(default=None, alias="id"), user_id: int = Depends(current_user)):
    svc.delete_history(user_id, history_id)
    return {"ok": True}


# ---------- 후기(별점) ----------

@router.get("/reviews/{nopo_id}")
def reviews(nopo_id: int, user_id: int | None = Depends(optional_user)):
    """평균 별점·후기. 로그인 없이도 볼 수 있다."""
    return svc.reviews_of(nopo_id, user_id)


class Review(BaseModel):
    stars: int = Field(ge=1, le=5)
    body: str = Field(default="", max_length=200)


@router.put("/reviews/{nopo_id}")
def put_review(nopo_id: int, body: Review, user_id: int = Depends(current_user)):
    result = svc.set_review(user_id, nopo_id, body.stars, body.body.strip())
    if result is None:
        raise HTTPException(status_code=404, detail="노포를 찾을 수 없습니다")
    if result == "not_visited":
        raise HTTPException(status_code=403, detail="다녀온 집만 별점을 남길 수 있어유")
    return result


@router.delete("/reviews/{nopo_id}")
def remove_review(nopo_id: int, user_id: int = Depends(current_user)):
    return svc.delete_review(user_id, nopo_id)
