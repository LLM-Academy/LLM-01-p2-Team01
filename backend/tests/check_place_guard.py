"""엉뚱한 말을 장소로 착각하지 않는지 (카카오 검색은 가짜로 바꿔서 본다, 돈·키 필요 없음).

backend 폴더에서: python -m tests.check_place_guard
"""

from app.services import chat

FAKE = {"hi": "하이플러스오피스텔", "갤러리아": "갤러리아백화점 타임월드점"}
chat._geocode = lambda name: {"name": FAKE[name], "lat": 36.35, "lng": 127.38, "dong": "둔산동", "daejeon": True} if name in FAKE else None

state = chat.new_state()
state.update(phase="asking", pending="first")
p = {k: None for k in ("spot", "when")}
rows = [{"name": "옛집", "dong": "둔산동", "lat": 36.351, "lng": 127.381}]
assert chat._unknown_place(dict(state), {**p}, "hi", rows) is None, "hi 를 장소로 봄"
said = chat._unknown_place(dict(state), {**p}, "갤러리아", rows)
assert said and "갤러리아" in said[0], said
FAKE["뭐 먹지"] = "오늘뭐먹지"
assert chat._unknown_place(dict(state), {**p}, "점심 뭐 먹지", rows) is None, "'뭐 먹지'를 가게 이름으로 봄"
print("ok")
