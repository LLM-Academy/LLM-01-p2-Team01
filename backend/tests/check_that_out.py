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
decide_message = c._decide_message  # run() 이 바꿔 끼우기 전의 진짜 함수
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


def skips_shown(msg):
    """추천까지 갔을 때 앞에서 보여 준 집을 빼고 찾는지 (after_another)."""
    st = c.new_state()
    st.update(menus=["칼국수"], phase="result", last_ids=[1, 2, 3], shown_ids=[1, 2, 3])
    c._decide_message, saved = decide_message, c.recommend
    c.recommend = lambda state, rows, message, after_another=False, **kw: {"type": "result", "state": state, "after": after_another, "menus": state["menus"]}
    res, _ = c._decide({"message": msg, "mode": "chat"}, st, rows)
    c.recommend = saved
    return res["after"], res["menus"]


assert c.parse("그거 말고 다른 칼국숫집", rows)["menus"] == ["칼국수"]
assert skips_shown("그거 말고 다른 칼국숫집") == (True, ["칼국수"])  # 같은 음식을 또 말해도 조건을 바꾼 게 아니다
assert skips_shown("다른 칼국숫집 보여 줘") == (True, ["칼국수"])
assert skips_shown("그거 말고 다른 집") == (True, ["칼국수"])
assert skips_shown("그거 말고 국밥") == (False, ["국밥"])  # 음식을 바꾸면 새 조건으로 찾는다
print("그거 말고 ok")
