"""먼 집을 "걷기 귀찮다면"으로 내밀거나 3곳을 채우는 데 쓰지 않는지, 옆 동의 가까운 집도 보는지 (DB·키 필요 없음).

backend 폴더에서: python -m tests.check_near
"""

import json
import re
from datetime import date

from app.services import chat as c

LAT, LNG = 36.35, 127.38


def shop(i, dong, minutes, year=1990, **more):
    """기준점에서 북쪽으로 걸어서 minutes 분인 집."""
    return {"id": i, "name": f"집{i}", "dong": dong, "district": "서구", "category": "주점", "menu_keyword": None, "tag_names": [], "menus": [],
            "lat": LAT + minutes * c.WALK_M_PER_MIN / 1.3 / 111000, "lng": LNG, "license_date": date(year, 1, 1), "is_good_price": False, "is_model_restaurant": False,
            "is_food_safe": False, "good_price_menu": None, "open_hours": None, "closed_days": None, "naver_hours": None, "walk_min_daejeon_station": minutes,
            "walk_min_sungsimdang": None, "walk_min_ballpark": None} | more


c.to_public = lambda r: {k: r[k] for k in ("id", "name", "dong", "category")}
c._closed_at = lambda r, when: False


def ask(rows, spot=None, dong=None, after=False, **cond):
    spots = {}
    for r in rows:
        spots.setdefault(r["dong"], []).append((r["lat"], r["lng"]))
    c._SPOTS.set(spots)
    c._BESIDE.clear()
    st = c.new_state()
    st.update(cond)
    st["area"] = {"district": "서구" if dong else None, "dong": dong} | ({"spot": {"name": "타임월드", "lat": LAT, "lng": LNG, **spot}} if spot is not None else {})
    res = c.recommend(st, rows, "", after_another=after)
    return [(it["nopo"]["id"], (it["criterion"] or {}).get("label")) for it in res["items"]], res


def ids(got):
    return [i for i, _ in got[0]]


NEAR = "걷기 귀찮다면"
# 1) 제일 가까운 집이 30분이면 "걷기 귀찮다면"을 붙이지 않는다
got = ask([shop(1, "둔산동", 30)], spot={}, dong="둔산동")
assert ids(got) == [1] and got[0][0][1] != NEAR, got[0]
# 2) 가까운 집에는 붙인다
assert (1, NEAR) in ask([shop(1, "둔산동", 8), shop(2, "둔산동", 12, 1980)], spot={}, dong="둔산동")[0]
# 3) 먼 집으로 3곳을 채우지 않는다. 20분 걷겠다고 한 손님에게는 그 안의 집을 보여 준다
far = [shop(1, "둔산동", 6), shop(2, "둔산동", 18, 1980), shop(3, "둔산동", 19), shop(4, "둔산동", 19)]
got = ask(far, spot={}, dong="둔산동")
assert len(ids(got)) == 2 and "나머지는 좀 걸어야" in got[1]["_few"], got
assert len(ids(ask(far, spot={}, dong="둔산동", walk_said=20))) == 3
# 4) 동 이름만 말해도 바로 옆 동 집을 같이 본다. 말한 동 집이 먼저고, 먼 동은 넣지 않는다
rows = [shop(1, "둔산동", 0), shop(2, "탄방동", 8, 1970), shop(3, "봉명동", 40)]
got = ask(rows, dong="둔산동")
assert ids(got) == [1, 2] and "바로 옆 탄방동" in got[1]["_few"], got
# 5) 구가 달라도 바로 옆이면 본다
assert 2 in ids(ask([shop(1, "둔산동", 0), shop(2, "오정동", 8, district="대덕구")], dong="둔산동"))
# 6) 같은 음식이 다 멀면 한 곳만 보여 준다 (걸어서 60분 집을 끼워 넣지 않는다)
rows = [shop(1, "탄방동", 26), shop(2, "봉명동", 60), shop(3, "탄방동", 14, category="밥·국")]
assert ids(ask(rows, spot={"walk": 15}, categories=["주점"])) == [1, 3]

# 옆 동네까지 넓혀도 30분 넘는 집은 내밀지 않고, 가까운 다른 음식을 보여 준다
rows = [shop(1, "둔산동", 5, menu_keyword="칼국수"), shop(2, "탄방동", 44, menu_keyword="칼국수"), shop(3, "탄방동", 9)]
assert ids(ask(rows, spot={"walk": 15}, dong="둔산동", menus=["칼국수"], shown_ids=[1], after=True)) == [3]
# 초밥은 메뉴판에서 찾는다. 유부초밥만 파는 집은 아니다
sushi = [shop(1, "둔산동", 5, menus=[{"name": "모듬초밥"}]), shop(2, "둔산동", 5, menus=[{"name": "유부초밥"}])]
assert ids(ask(sushi, dong="둔산동", menus=["초밥"])) == [1]
assert re.search(c.DISHES["초밥"], "스시") and not re.search(c.DISHES["초밥"], "유부초밥") and set(c.DISHES) >= {"스파게티", "햄버거"}
# 동네 이름만 말했을 때: 그 음식 집이 문을 닫았어도 같은 구의 먼 동네 집을 "옆 동네"라며 내밀지 않는다 (궁동 햄버거에 원내동)
rows = [shop(1, "둔산동", 0, menus=[{"name": "치즈버거"}]), shop(2, "둔산동", 0), shop(3, "봉명동", 80, 1950)]
c._closed_at = lambda r, when: r["id"] == 1
assert ids(ask(rows, dong="둔산동", menus=["햄버거"])) == [2]
c._closed_at = lambda r, when: False
# 음식까지 넓혀도 30분 안에 아무 집도 없으면 제일 가까운 집이라도 보여 준다
assert ids(ask([shop(1, "둔산동", 40), shop(2, "둔산동", 90)], spot={}, dong="둔산동", menus=["칼국수"])) == [1]
# 왜 더 묻는지: 질문에는 남은 집 수를 싣고, 3곳 이하면 묻지 않는다
st = c.new_state()
st["area"] = {"district": "서구", "dong": "둔산동"}
many = [shop(i, "둔산동", 5, menu_keyword=["칼국수", "국밥"][i % 2]) for i in range(6)]
assert c._ask(json.loads(json.dumps(st)), "choice", many)["left"] == 6 and c._ask(st, "choice", many[:3])["type"] == "result"
# 7) AI ① 이 배포 앱에서 잘못 읽은 말
rows = [shop(1, "은행동", 5, menu_keyword="짜장·짬뽕"), shop(2, "은행동", 5, menu_keyword="두루치기")]


def fixed(message, state=None, **ai):
    st = c.new_state()
    st.update(state or {})
    plain = c.parse(message, rows)
    p = c.parse("", rows) | {"by_ai": True, "no_matter": []} | ai
    c._fix_ai(p, plain, st, message, rows)
    return p, st


assert fixed("중앙로역", place="daejeon_station")[0]["place"] is None  # 중앙로역은 대전역이 아니다
assert fixed("기차역 앞", place="daejeon_station")[0]["place"] == "daejeon_station"
p, st = fixed("안 매운 걸로 바꿔줘", {"menus": sorted(c.SPICY_MENUS)}, menus=["짜장·짬뽕"])
assert not p["menus"] and not st["menus"], (p["menus"], st["menus"])  # 매운 거 대신 짬뽕을 내밀지 않는다
assert fixed("안 매운 짜장면으로", {"menus": sorted(c.SPICY_MENUS)}, menus=["짜장·짬뽕"])[0]["menus"] == ["짜장·짬뽕"]
st = c.new_state()
c._set_with(st, "아이")
assert "주점" in st["exclude_categories"]
print("ok")
