"""'그거 말고'를 상황에 맞게 읽는지 (DB·키 필요 없음). AI ① 은 배포 앱에서 실제로 나온 값(칼국수를 뺌)을 흉내 낸다.

backend 폴더에서: python -m tests.check_that_out
"""

from app.services import chat as c


def fake_understand(message, state, rows, sid):
    p = c.parse(message, rows)
    if "말고" in message:  # 배포 앱의 AI ① 이 "그거 말고"를 칼국수 빼기로 읽었다
        p["ex_menus"] = list(dict.fromkeys(p["ex_menus"] + ["칼국수"]))
    return p


c.understand = fake_understand
rows = [{"id": i, "name": f"집{i}", "menu_keyword": "칼국수" if i <= 7 else "국밥", "category": "면" if i <= 7 else "밥·국",
         "dong": "정동", "district": "동구", "tag_names": [], "menus": []} for i in range(1, 13)]


def run(msg, focus=None):
    st = c.new_state()
    st.update(menus=["칼국수"], phase="result", last_ids=[1, 2, 3], shown_ids=[1, 2, 3], picks=[[1, 2, 3]], focus=focus)
    seen = {}
    c._decide_message = lambda req, state, rows, message, p: seen.setdefault("p", p) and {"type": "result", "state": state}
    res, _ = c._decide({"message": msg, "mode": "chat"}, st, rows)
    p = seen.get("p")
    if p is None:
        return f"[{res['type']}] {res.get('message')}"
    return f"another={p['another']} ordinal={p.get('ordinal')} ex_menus={p['ex_menus']}"


assert run("그거 말고").startswith("[reply]")  # 가게인지 음식인지 모르면 묻는다
for msg in ("그거 말고 다른 칼국숫집", "그 집들 말고", "그거 말고 다른 집"):
    assert run(msg) == "another=True ordinal=None ex_menus=[]", (msg, run(msg))  # 가게만 바꾼다
for msg in ("그거 말고 다른 음식", "그거 말고 다른 거 먹고 싶어"):
    assert "ex_menus=['칼국수']" in run(msg), (msg, run(msg))  # 음식을 바꾼다
assert "ordinal=1" in run("그거 말고", focus=2)  # 짚은 집이 있으면 그 집만 바꾼다
print("그거 말고 ok")
