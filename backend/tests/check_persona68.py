"""가상 손님 68명 대화(2026-12-21)에서 찾은 잘못. DB·AI 없이 규칙만 본다: python tests/check_persona68.py"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services import chat as c, chat_answers as a

HERE = {"name": "서대전역", "lat": 36.3225, "lng": 127.4033, "dong": "오류동", "daejeon": True}
c._geocode = lambda name: HERE if name == "서대전역" else None


def shop(i, dong="둔산동", category="밥·국", menu=None, menus=(), **kw):
    return {"id": i, "name": f"가게{i}", "category": category, "menu_keyword": menu, "district": "서구", "dong": dong, "lat": 36.35, "lng": 127.38,
            "license_date": date(1980, 1, 1), "tag_names": [], "menus": [{"name": m, "price": None, "is_main": False} for m in menus], "menu_info": None, "open_hours": None,
            "is_model_restaurant": False, "is_food_safe": False, "is_good_price": False, "good_price_menu": None,
            "walk_min_daejeon_station": 5, "walk_min_sungsimdang": 50, "walk_min_ballpark": 50, **kw}


rows = [shop(1, menu="짜장·짬뽕"), shop(2, menu="칼국수"), shop(3, menu="국수"), shop(4, menu="두루치기"), shop(5, menu="아귀·해물찜"), shop(6, category="주점")]
say = lambda text: c.parse(text, rows)

# 역 이름
assert say("서대전역에서 국밥")["place"] is None and say("대전역에서 국밥")["place"] == "daejeon_station"
st = c.new_state()
none = {**say(""), "place": None}
c.apply_parsed(st, {**none, "alias": ("서대전역", ["오류동"], ["중구"])})
assert st["area"]["spot"]["name"] == "서대전역"
c.apply_parsed(st, {**none, "place": "daejeon_station"})
assert st["from"]["key"] == "daejeon_station" and not st["area"].get("spot"), st["area"]
c.apply_parsed(st, {**none, "alias": ("서대전역", ["오류동"], ["중구"])})
assert st["from"] is None and st["area"]["alias"] == "서대전역"

# 빼는 말
assert "짜장·짬뽕" not in say("안 매운 걸로")["menus"] and "두루치기" in say("안 매운 걸로")["ex_menus"]
p = say("매운 짬뽕 말고 짜장")
assert "짜장·짬뽕" in p["menus"] and "짜장·짬뽕" not in p["ex_menus"], p
p = say("칼국수 말고 다른 국수")
assert p["menus"] == ["국수"] and p["ex_menus"] == ["칼국수"], (p["menus"], p["ex_menus"])
assert say("술 안 파는 데로")["ex_categories"] == ["주점"] and not say("술 안 파는 데로")["categories"]
assert "면" in say("밥이랑 면은 좀..")["ex_categories"]
assert say("매운탕")["menus"] == ["아귀·해물찜"]

# 메뉴판에서 찾기: 동죽(조개)은 죽이 아니고, 빼 달라는 칼국수를 국수라고 내밀지 않는다
st = c.new_state()
st["menus"] = ["죽"]
assert not c._dish(st, shop(7, menus=["동죽칼국수"])) and c._dish(st, shop(8, menus=["닭죽"])) == "죽"
st["menus"] = ["매운탕"]
assert c._dish(st, shop(10) | {"name": "강촌매운탕"}) == "매운탕" and not c._dish(st, shop(10))
st = c.new_state()
st["menus"], st["exclude_menus"] = ["국수"], ["칼국수"]
assert not c._dish(st, shop(9, menus=["칼국수"])) and c._dish(st, shop(9, menus=["칼국수", "비빔국수"])) == "비빔국수"

# 걷는 시간
assert say("대전역에서 40분밖에 없어요")["walk_min"] == 10 and say("40분 안으로")["walk_min"] == 40
assert say("목발 짚고 있어요")["walk_min"] == 10

# 추천한 뒤 묻는 말
two = [shop(1, menus=["백반"]), shop(2, menus=["비빔밥"])]
assert "비빔밥" in a.answer("두 번째 집 메뉴 뭐 있어", two, 1, 9, {}) and "백반" in a.answer("첫 번째는 뭐 파는 집이야?", two, 0, 9, {})
assert "2곳만" in a.answer("세 번째 집 메뉴 뭐 있어", two, 2, 9, {})
assert "길찾기" in a.answer("거기가 워디여", two, None, 9, {})
import re
assert re.search(c.NEXT_AREA, "옆 동네까지 넓혀줘") and re.search(c.NEXT_AREA, "탄방동 말고 옆동네는?") and not re.search(c.NEXT_AREA, "둔산동 근처")
assert re.search(a.NOT_OLD, "일식")

# AI 말투: 가게를 사람처럼 높이거나 말이 안 되는 문장은 버린다
from app.agent.speak import _clean_message
ask = lambda text: _clean_message(text, {"손님 상황": "부모님과 함께", "보기": ["9곳", "3곳", "2곳", "13곳"]}, {"type": "question"})
for odd in ("부모님이랑 드실 소고기집이면 연세 있는 집이 좋을 수도 있겠네유.", "동구에 노포가 있으시네유.", "면 노포가 찾아지는 데가 많네유.", "여쭤보긴 그렇지만 찾아 놨어유."):
    assert ask(odd + " 얼마나 오래된 집이 좋아유?") == "얼마나 오래된 집이 좋아유?", odd
assert ask("9곳, 3곳, 2곳 중에 어떤 분위기가 끌려유?") == "" and ask("분위기를 골라 주세유?") == ""  # 빈 글자면 정해 둔 질문을 그대로 쓴다
for fine in ("손님 모시고 가시네유. 어떤 게 좋으세유?", "연세 있으신 부모님이랑 가시네유. 얼마나 걸을 수 있으세유?", "봉명동에 13곳 있어유. 뭐가 땡겨유?"):
    assert ask(fine) == fine, ask(fine)
# 손님이 말하지 않은 어른을 지어내지 않는다 (부모님이라고 했는데 "어머님이랑")
who = lambda text, said: _clean_message(text, {"손님 상황": said, "손님 조건": {}}, {"type": "result", "items": [], "widened_note": None, "state": c.new_state()})
assert who("어머님이랑 가신다니 골라 놨어유.", "부모님과 함께") == "" and who("어머님이랑 가신다니 골라 놨어유.", "어머니와 함께") and who("부모님이랑 가신다니 골라 놨어유.", "부모님과 함께")
assert who("어른이랑 가신다니 골라 놨어유.", "")
print("ok")
