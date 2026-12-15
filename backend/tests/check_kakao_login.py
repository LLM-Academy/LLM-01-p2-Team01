"""카카오 로그인 흐름 (카카오 서버·DB 는 가짜로 바꿔서 본다, 키 필요 없음).

backend 폴더에서: python -m tests.check_kakao_login
"""

import os

os.environ.update(KAKAO_REST_API_KEY="testkey", APP_URL="https://nopo.example")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers import me  # noqa: E402

me._kakao = lambda url, data=None, token=None: (
    {"access_token": "t"} if "oauth/token" in url else {"id": 42, "kakao_account": {"profile": {"nickname": "지호"}}})
me.svc.get_or_create_user = lambda provider, pid, nick: 7 if (provider, pid, nick) == ("kakao", "42", "지호") else 0

c = TestClient(app, base_url="https://nopo.example", follow_redirects=False)
r = c.get("/api/auth/kakao")
loc = r.headers["location"]
assert r.status_code == 307 and "client_id=testkey" in loc and "nopo.example%2Fapi%2Fauth%2Fkakao%2Fcallback" in loc, loc
state = c.cookies.get("kakao_state")
assert state and f"state={state}" in loc

bad = c.get("/api/auth/kakao/callback", params={"code": "x", "state": "wrong"})
assert bad.headers["location"].endswith("login=fail"), "state 가 다르면 실패해야 함"

c.cookies.set("kakao_state", state)
ok = c.get("/api/auth/kakao/callback", params={"code": "x", "state": state})
assert ok.headers["location"].endswith("login=ok"), ok.headers["location"]
assert me._unsign(ok.cookies.get("nopo_uid")) == 7
print("ok")
