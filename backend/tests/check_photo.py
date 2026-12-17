"""도감 사진 확인 시험. backend 폴더에서: python -m tests.check_photo
사진 파일 두 개(가게 메뉴)를 붙이면 환경변수 LLM_API_KEY 로 실제로도 물어본다(돈이 조금 든다)."""

import sys
from pathlib import Path

from app.agent import client, photo

PAIR = {"out": (b"a", "image/jpeg"), "menu": (b"b", "image/jpeg")}
_ask, sent = photo.ask_json, {}


def say(answer):
    photo.ask_json = lambda *a, **k: sent.update(k) or answer
    return photo.wrong_photo(PAIR, 1)


assert say({"out": True, "menu": True}) is None and sent["images"] == [PAIR["out"], PAIR["menu"]]
assert say(None) is None, "AI 를 못 쓰면 통과"
assert "가게 사진" in say({"out": False, "menu": True}) and "메뉴 사진" in say({"out": True, "menu": False})
assert "두 장 다" in say({"out": False, "menu": False})
# 한 장만 올려도 된다
for kind, name in (("out", "가게 사진"), ("menu", "메뉴 사진")):
    photo.ask_json = lambda *a, **k: sent.update(k, data=a[2], schema=a[3]) or {kind: False}
    assert name in photo.wrong_photo({kind: PAIR[kind]}, 1)
    assert sent["data"] == {"순서": [name]} and sent["images"] == [PAIR[kind]] and sent["schema"]["required"] == [kind]


# Anthropic 으로 나가는 모양: 사진 두 장 다음에 글
class _Fake:
    def __init__(self):
        self.messages = self

    def create(self, **kw):
        sent.update(kw)
        raise client.anthropic.AnthropicError("가짜")


photo.ask_json = _ask
_client, _key = client._client, client.os.environ.get("LLM_API_KEY")
client._client = lambda key: _Fake()
client.os.environ["LLM_API_KEY"] = "test"
assert photo.wrong_photo(PAIR, 1) is None
parts = sent["messages"][0]["content"]
assert [p["type"] for p in parts] == ["image", "image", "text"] and parts[0]["source"] == {"type": "base64", "media_type": "image/jpeg", "data": "YQ=="}
client._client = _client
client.os.environ["LLM_API_KEY"] = _key or ""

# 걸린 사진은 저장하지 않고 422 와 까닭을 준다
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import me

app = FastAPI()
app.include_router(me.router)
app.dependency_overrides[me.current_user] = lambda: 1
saved = []
me.svc.save_card = lambda *a: saved.append(a) or {"out": "x", "menu": "y"}
files = {k: (k + ".jpg", b"x", "image/jpeg") for k in ("out", "menu")}
me.wrong_photo = lambda photos, user: "아니에유"
r = TestClient(app).put("/cards/1/photos", files=files)
assert r.status_code == 422 and r.json()["detail"] == "아니에유" and not saved
me.wrong_photo = lambda photos, user: None
assert TestClient(app).put("/cards/1/photos", files=files).status_code == 200 and len(saved) == 1
assert TestClient(app).put("/cards/1/photos", files={"out": files["out"]}).status_code == 200 and list(saved[-1][2]) == ["out"]
assert TestClient(app).put("/cards/1/photos").status_code == 422 and len(saved) == 2, "사진이 한 장도 없으면 안 된다"
print("사진 확인 ok")

if len(sys.argv) == 3:
    mime = lambda p: "image/png" if p.endswith("png") else "image/jpeg"
    print(photo.wrong_photo({k: (Path(p).read_bytes(), mime(p)) for k, p in zip(("out", "menu"), sys.argv[1:])}, 1) or "통과")
