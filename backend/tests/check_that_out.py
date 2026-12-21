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

# 해산물 알레르기: 이름·대표 메뉴·착한가격 메뉴에 해산물이 보이면 빼고, "여기도 ○○ 팔아유"에도 쓰지 않는다
from app.services import chat_answers as ans
for msg in ("새우 못 먹어", "해산물 알레르기 있어", "알레르기가 있어서 조개는 안 돼", "굴 알레르기"):
    assert ans.cautions(msg) == ["fish"], msg
for msg in ("해산물 말고", "회식인데 못 먹는 거 없어", "이게 못 먹을 정도야?", "칼국수 먹고 싶어"):
    assert "fish" not in ans.cautions(msg), msg
shop = lambda name, *menus, good=None: {"name": name, "good_price_menu": good, "menus": [{"name": m, "is_main": True, "price": None} for m in menus]}
assert ans.sells_fish(shop("신가네해물손칼국수")) and ans.sells_fish(shop("본가칼국수", "바지락칼국수")) and ans.sells_fish(shop("본가칼국수", good="바지락칼국수"))
assert not ans.sells_fish(shop("전통칼국수", "칼국수", "수육(소)")) and not ans.sells_fish(shop("굴다리식당", "백반"))
assert c._dish(c.new_state() | {"menus": ["짜장·짬뽕"], "cautions": ["fish"]}, shop("집", "삼선짜장") | {"menu_keyword": None, "category": "중식"}) is None


def fixed(msg, last=(1, 2, 3), good=()):
    """_fix_ai 를 거친 뒤의 (p, state)."""
    st = c.new_state()
    st.update(menus=["칼국수"], last_ids=list(last), phase="result" if last else "asking")
    shops = [r | {"is_good_price": r["id"] in good} for r in rows]
    p = fake_understand(msg, st, rows, None)
    c._fix_ai(p, c.parse(msg, rows), st, msg, shops)
    return p, st


# 추천 전에 달수가 물을 때 "그거 말고": 찾던 칼국수는 빼지 않는다
p, _ = fixed("그거 말고", last=())
assert not p["ex_menus"] and not p["another"]
assert not fixed("그거 말고 딴집", last=())[0]["ex_menus"]
# "너무 비싸": 착한가격업소가 아닌 집만 다시 안 보여 준다. 짚은 집이 있으면 그 집만
assert fixed("너무 비싸", good=(2,))[1]["rejected_ids"] == [1, 3]
assert fixed("첫 번째는 너무 비싸")[1]["rejected_ids"] == [1]
assert fixed("비싸도 돼")[1]["rejected_ids"] == [] and fixed("비싸지 않아?")[1]["rejected_ids"] == []
# 알아서 골라 달라는 말, 한 집을 고른 이유
assert c._has(c.ONE, "몰라 알아서 해줘") and not c._has(c.ONE, "알아서 해줘 다시")
one = {"id": 1, "name": "생일집", "dong": "중동", "district": "동구", "menu_keyword": "국밥", "category": "밥·국", "license_date": c.date(1979, 1, 1),
       "is_good_price": True, "is_model_restaurant": False, "is_food_safe": False, "menus": []}
assert ans.answer("왜 그 집이야?", [one], None, 1, {}).startswith("생일집: 중동, 국밥")

# 둔산동에 고깃집이 없고 15분 안에 다른 집도 없으면: 구 전체가 아니라 가까운 고깃집부터 (도마동이 탄방동보다 먼저 나왔다)
def gogi(i, dong, lat, cat="고기"):
    return {"id": i, "name": f"집{i}", "dong": dong, "district": "서구", "category": cat, "menu_keyword": None, "tag_names": [], "menus": [], "lat": lat, "lng": 127.38}


st = c.new_state() | {"categories": ["고기"], "area": {"district": "서구", "dong": "둔산동"}}
town = [gogi(1, "둔산동", 36.350, "분식"), gogi(2, "도마동", 36.315), gogi(3, "탄방동", 36.343), gogi(4, "변동", 36.325, "분식")]
saved, c.candidates = c.candidates, lambda state, rows, relax=(): [r for r in rows if ("food" in relax or c._food_ok(state, r)) and c._area_ok(state, r, relax)]
food, near = c._food_or_near(st, town, {1}, False)
c.candidates = saved
assert [r["id"] for r in food] == [3] and near == []  # 걸어서 30분이 넘는 도마동은 끼워 넣지 않는다

# 해장: 육개장도 파는 고깃집은 국밥집보다 뒤이고, 무엇을 파는지 말한다
st = c.new_state() | {"tags": ["해장"]}
meat = gogi(5, "오정동", 36.35) | {"tag_names": ["해장"], "menus": [{"name": "육회비빔밥, 육개장, 곰탕", "price": None, "is_main": True}]}
soup = gogi(6, "중동", 36.33, "밥·국") | {"tag_names": ["해장"], "menus": [{"name": "순대국밥", "price": None, "is_main": True}]}
assert c._dish(st, meat) == "육개장" and not c._main_food(st, meat) and c._main_food(st, soup)
assert c._dish(c.new_state(), meat) is None
print("그거 말고 ok")
