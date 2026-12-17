"""마이페이지 API (docs/api.md "마이페이지").

로그인: 카카오 로그인(/api/auth/kakao). 로컬 테스트 로그인은 DEV_LOGIN=1 일 때만 열리고, 배포(Render)에는 이 값을 넣지 않는다.
로그인한 사용자는 서명한 쿠키(nopo_uid)로 구분한다. 소셜 로그인이 붙으면 같은 쿠키를 거기서 만든다.
"""

import hashlib
import hmac
import json
import os
import secrets
import urllib.parse
import urllib.request
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.agent.photo import wrong_photo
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


def _login(response: Response, user_id: int, secure: bool = False):
    response.set_cookie(COOKIE, _sign(user_id), httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30, secure=secure)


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


# ---------- 카카오 로그인 (REST API 방식: 카카오 → /api/auth/kakao/callback → 쿠키) ----------

def _kakao_conf(request: Request):
    client_id = os.environ.get("KAKAO_CLIENT_ID") or os.environ.get("KAKAO_REST_API_KEY")
    base = (os.environ.get("APP_URL") or str(request.base_url)).rstrip("/")
    return client_id, f"{base}/api/auth/kakao/callback", base


def _kakao(url, data=None, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = urllib.parse.urlencode(data).encode() if data else None
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=5) as res:
        return json.load(res)


@router.get("/auth/kakao")
def kakao_start(request: Request):
    client_id, redirect_uri, base = _kakao_conf(request)
    if not client_id:
        return RedirectResponse(f"{base}/?login=fail")
    state = secrets.token_urlsafe(16)
    url = "https://kauth.kakao.com/oauth/authorize?" + urllib.parse.urlencode(
        {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "state": state})
    res = RedirectResponse(url)
    # 다른 사이트가 남의 code 로 로그인시키지 못하게 state 를 쿠키와 맞춰 본다
    res.set_cookie("kakao_state", state, httponly=True, samesite="lax", max_age=600, secure=base.startswith("https"))
    return res


@router.get("/auth/kakao/callback")
def kakao_callback(request: Request, code: str | None = None, state: str | None = None,
                   kakao_state: str | None = Cookie(default=None)):
    client_id, redirect_uri, base = _kakao_conf(request)
    fail = RedirectResponse(f"{base}/?login=fail")
    fail.delete_cookie("kakao_state")
    if not code or not state or not kakao_state or not hmac.compare_digest(state, kakao_state):
        return fail
    form = {"grant_type": "authorization_code", "client_id": client_id, "redirect_uri": redirect_uri, "code": code}
    if os.environ.get("KAKAO_CLIENT_SECRET"):
        form["client_secret"] = os.environ["KAKAO_CLIENT_SECRET"]
    try:
        token = _kakao("https://kauth.kakao.com/oauth/token", form)["access_token"]
        user = _kakao("https://kapi.kakao.com/v2/user/me", token=token)
    except Exception:
        return fail
    nickname = ((user.get("kakao_account") or {}).get("profile") or {}).get("nickname") or "손님"
    user_id = svc.get_or_create_user("kakao", str(user["id"]), nickname[:20])
    res = RedirectResponse(f"{base}/?login=ok")
    res.delete_cookie("kakao_state")
    _login(res, user_id, secure=base.startswith("https"))
    return res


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
    """탈퇴: 계정과 사진·취향·기록·찜·도감을 모두 지운다. 후기는 '탈퇴한 사용자'로 남는다."""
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
    if result == "has_review":
        raise HTTPException(status_code=409, detail="이 집에 쓴 후기를 먼저 삭제해 줘유")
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


@router.get("/cards/photos")
def card_photos(user_id: int = Depends(current_user)):
    return svc.card_photos(user_id)


@router.put("/cards/{nopo_id}/photos")
def save_card(nopo_id: int, out: UploadFile | None = File(None), menu: UploadFile | None = File(None), user_id: int = Depends(current_user)):
    """사진은 한 장만 있어도 된다."""
    photos = {}
    for kind, file in (("out", out), ("menu", menu)):
        if file is None:
            continue
        if file.content_type not in MIMES:
            raise HTTPException(status_code=415, detail="JPG·PNG·WEBP 사진만 올릴 수 있어유")
        image = file.file.read(svc.MAX_PHOTO + 1)
        if len(image) > svc.MAX_PHOTO:
            raise HTTPException(status_code=413, detail="사진이 너무 커유 (500KB까지)")
        photos[kind] = (image, file.content_type)
    if not photos:
        raise HTTPException(status_code=422, detail="가게 사진이나 메뉴 사진을 한 장은 올려 줘유")
    if wrong := wrong_photo(photos, user_id):
        raise HTTPException(status_code=422, detail=wrong)
    saved = svc.save_card(user_id, nopo_id, photos)
    if saved is None:
        raise HTTPException(status_code=404, detail="노포를 찾을 수 없습니다")
    return saved


@router.get("/cards/{nopo_id}/photos/{kind}")
def card_photo(nopo_id: int, kind: Literal["out", "menu"], user_id: int = Depends(current_user)):
    """내가 올린 사진만 준다."""
    found = svc.card_photo(user_id, nopo_id, kind)
    if not found:
        raise HTTPException(status_code=404)
    image, mime = found
    return Response(image, media_type=mime, headers={"Cache-Control": "private, no-cache"})


@router.get("/likes")
def likes(ids: list[int] = Query(default=[], max_length=50), user_id: int | None = Depends(optional_user)):
    """하트 옆 숫자. 로그인 없이도 볼 수 있다."""
    return svc.likes(ids, user_id)


@router.get("/scores")
def scores():
    """노포지도 정렬에 쓰는 찜 수·평균 별점. 로그인 없이도 볼 수 있다."""
    return svc.scores()


# ---------- 저장한 코스 ----------

class Course(BaseModel):
    nopo_id: int
    spots: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(min_length=1, max_length=5)
    start: Literal["", "sungsimdang", "daejeon_station", "ballpark"] = ""


@router.get("/me/courses")
def courses(user_id: int = Depends(current_user)):
    return svc.list_courses(user_id)


@router.post("/me/courses")
def add_course(body: Course, user_id: int = Depends(current_user)):
    result = svc.save_course(user_id, body.nopo_id, body.spots, body.start)
    if result is None:
        raise HTTPException(status_code=404, detail="노포를 찾을 수 없습니다")
    if result == "full":
        raise HTTPException(status_code=409, detail=f"코스는 {svc.MAX_COURSES}개까지 저장할 수 있어유")
    return {"id": result}


@router.delete("/me/courses/{course_id}")
def remove_course(course_id: int, user_id: int = Depends(current_user)):
    svc.delete_course(user_id, course_id)
    return {"ok": True}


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
