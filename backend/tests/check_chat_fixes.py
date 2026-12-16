"""시험 사용자가 찾은 챗봇 문제 3개가 다시 생기지 않는지 (DB·키 필요 없음).

backend 폴더에서: python -m tests.check_chat_fixes
"""

from app.services import chat

# 1) 12/19 11:30 으로 정한 뒤 "3시 기차 타야 해" → 방문 시간은 그대로
assert chat.parse_when("3시 기차 타야 해") is None
state = chat.new_state()
state["when"] = chat._when(chat.date(2026, 12, 19), 690)
p = chat.parse("", [])
p["when"] = chat.parse_when("저녁 7시로")
chat.apply_parsed(state, p)
assert state["when"]["date"] == "2026-12-19" and state["when"]["min"] == 1140, state["when"]

# 2) 뜨끈한 걸 찾으면 '뜨끈한국물' 태그가 붙은 냉면집은 뺀다
cold = {"menu_keyword": "냉면", "name": "흥미냉면", "category": "면", "tag_names": ["뜨끈한국물"]}
soup = {"menu_keyword": "국밥", "name": "함경도집", "category": "밥·국", "tag_names": ["뜨끈한국물"]}
state = chat.new_state()
state["tags"] = ["뜨끈한국물"]
assert not chat._food_ok(state, cold) and chat._food_ok(state, soup)
state["menus"] = ["냉면"]  # 냉면을 직접 말했으면 뺄 이유가 없다
assert chat._food_ok(state, cold)

# 3) "유성으로" 를 유성구로 알아듣는다 (유성온천은 장소)
assert chat.parse("유성으로", [])["districts"] == ["유성구"]
assert chat.parse("유성온천 근처", [])["districts"] == []
assert chat.MAX_QUESTIONS == 4

# 4) 누구랑 가는지가 순위 가산점에 들어간다 (부모님 → 넓은 가게)
big = {"id": 1, "tag_names": ["넓은가게"], "menu_keyword": None, "name": "큰집"}
small = {"id": 2, "tag_names": ["작은가게"], "menu_keyword": None, "name": "작은집"}
state = chat.new_state()
chat._set_with(state, "부모")
assert chat._bonus(big, state) > chat._bonus(small, state)
print("ok")

# 5) 오타 대신 맛으로 말해도 알아듣기(규칙): "맵고" → 매운 메뉴, "매운 거 말고"·"고기는 질렸고" → 빼기
rows = [{"menu_keyword": "두부두루치기", "dong": None, "district": None}, {"menu_keyword": "국밥", "dong": None, "district": None}]
assert "두부두루치기" in chat.parse("좀 맵고 맛있는 거 ㅇ벗어?", rows)["menus"]
assert "두부두루치기" in chat.parse("매운 거 말고", rows)["ex_menus"]
assert chat.parse("국밥은 싫어", rows)["ex_menus"] == ["국밥"]
assert chat.parse("고기는 질렸고", rows)["ex_categories"] == ["고기"]
print("ok")

# 걷기 20분 안을 고르면 거리 카드가 맨 뒤, "가까운 데"라고 했으면 맨 앞
def _shop(i, walk, **kw):
    return {"id": i, "name": f"집{i}", "category": "밥·국", "menu_keyword": None, "tag_names": [], "license_date": chat.date(1980 + i, 1, 1),
            "is_good_price": False, "is_model_restaurant": False, "is_food_safe": False, "walk": walk, "dong": None, "district": None, **kw}
_saved = chat._walk, chat.to_public
chat._walk, chat.to_public = (lambda s, r: (r["walk"], "대전역", "said")), (lambda r: r)
_pool = [_shop(1, 3), _shop(2, 12, is_good_price=True), _shop(3, 18, is_model_restaurant=True)]
def _keys(minutes, prefs=(), tiers=None):
    s = chat.new_state()
    s["max_walk_min"], s["prefs"] = minutes, list(prefs)
    return [it["criterion"]["key"] for it in chat.pick_three(s, tiers or [(None, _pool)])]
assert _keys(20) == ["price", "hygiene", "distance"], _keys(20)
assert _keys(10) == _keys(None) == _keys(20, ["distance"]) == ["distance", "price", "hygiene"]
assert _keys(20, tiers=[(None, _pool[:1]), ("거리", _pool[1:])])[0] == "distance"  # 딱 맞는 집이 넓힌 집보다 먼저
chat._walk, chat.to_public = _saved
print("거리 카드 순서 ok")

# 딱 맞는 집이 2곳이면 2곳만. 하나도 없을 때만 조건을 넓히고, "다른 데"를 누르면 그다음을 보여 준다
_saved = chat._walk, chat.to_public, chat.candidates
chat._walk, chat.to_public = (lambda s, r: (r["walk"], "대전역", "said")), (lambda r: r)
def _rec(exact, wide, another=False, shown=()):
    chat.candidates = lambda s, rows, relax=(): exact + wide if relax else exact
    s = chat.new_state()
    s["shown_ids"] = list(shown)
    return chat.recommend(s, [], "", another)
_ids = lambda r: {it["nopo"]["id"] for it in r["items"]}
r = _rec(_pool[:2], [_pool[2]])
assert _ids(r) == {1, 2} and not r["widened_note"] and "2곳이에유" in r["_few"], r
assert _ids(_rec(_pool[:1], _pool[1:])) == {1}
r = _rec(_pool, [])
assert _ids(r) == {1, 2, 3} and "_few" not in r
r = _rec([], _pool)
assert _ids(r) == {1, 2, 3} and "없어서" in r["widened_note"] and "_few" not in r
r = _rec(_pool[:2], [_pool[2]], another=True, shown=[1, 2])
assert _ids(r) == {3} and "다 보여 드려서" in r["widened_note"] and "_few" not in r, r
# 거리만 넓혀도 나오면 다른 음식으로 채우지 않는다. 1곳만 본 뒤 "다른 데"는 음식까지 넓혀 찾고, 3곳을 봤으면 기준을 묻는다
_by = {(): [], ("mood",): [], ("mood", "distance"): _pool[:1]}
chat.candidates = lambda s, rows, relax=(): _by.get(tuple(relax), _pool)
def _again(shown):
    s = chat.new_state()
    s["shown_ids"] = shown
    return chat.recommend(s, [], "", bool(shown))
assert _ids(_again([])) == {1} and _ids(_again([1])) == {2, 3}
assert _again([1, 2, 3])["type"] == "priority"
chat._walk, chat.to_public, chat.candidates = _saved
print("맞는 곳만 추천 ok")

# "뭐가 제일 중요해유?"에 둘 이상 말하기: 말한 순서대로 다 듣고, 둘 다 맞는 집이 먼저
assert chat._said_priorities("메뉴랑 분위기라고") == ["menu", "mood"]
assert chat._said_priorities("위생이랑 거리랑 가격") == ["hygiene", "distance", "price"]
assert chat._said_priorities("거리는 상관없고 가격") == ["price"] == chat._said_priorities("거리 말고 가격")
_saved = chat._walk, chat.candidates
chat._walk = lambda s, r: (r["walk"], "대전역", "said")
_pool = [_shop(1, 3), _shop(2, 5, menu_keyword="국밥"), _shop(3, 9, menu_keyword="국밥", tag_names=["골목안"]), _shop(4, 1, tag_names=["시장통"])]
chat.candidates = lambda s, rows, relax=(): _pool
_rank = lambda key: [r["id"] for r in chat.ranked(chat.new_state(), _pool, key)]
assert _rank("menu+mood")[0] == 3 and set(_rank("menu+mood")) == {2, 3, 4}, _rank("menu+mood")
assert _rank("distance") == [4, 1, 2, 3] and _rank("years") == [1, 2, 3, 4] and _rank("menu") == [2, 3] and _rank("mood") == [3, 4]
assert _rank("distance+years")[0] == 1, _rank("distance+years")
chat._walk, chat.candidates = _saved

# 코스를 본 뒤 말한 출발지: 이름만 뽑아 찾고, 모르면 되묻는다
_saved = chat._geocode
chat._geocode = lambda n: {"name": n, "lat": 36.3, "lng": 127.4, "dong": None, "daejeon": n != "서울역"} if n in ("시청역", "서울역", "둔산동 이마트") else None
_go = lambda m: chat._course_start(chat.new_state(), m)
for said, name in (("난 시청역에서 출발하는 거야.", "시청역"), ("시청역 출발", "시청역"), ("출발은 시청역이야", "시청역"), ("아니 나는 둔산동 이마트에서 갈 거야", "둔산동 이마트")):
    assert _go(said).get("start", {}).get("name") == name, (said, _go(said))
assert _go("대전역에서 출발")["start"]["key"] == "daejeon_station"
assert all(_go(m)["type"] == "reply" for m in ("서울역에서 출발", "집에서 출발", "지금 출발해", "없는곳에서 출발"))
chat._geocode = _saved
print("기준 두 개·코스 출발지 ok")

# 둔산동에서 추천받은 뒤 "대전역에서 출발": 걸어갈 수 없는 둔산동은 잊고, 걸어갈 수 있는 동네는 남긴다
_rows = [_shop(1, 5, dong="중동", district="동구"), _shop(2, 70, dong="둔산동", district="서구")]
_col = chat.LANDMARKS["daejeon_station"]["column"]
for r in _rows:
    r[_col] = r["walk"]
_saved = chat.recommend
chat.recommend = lambda state, rows, message, after_another=False: state
def _after(dong):
    s = chat.new_state()
    s["phase"], s["area"] = "result", {"district": None, "dong": dong}
    return chat._decide_after_place({}, s, _rows, "대전역에서 출발", chat.parse("대전역에서 출발", _rows))["area"]["dong"]
assert _after("둔산동") is None and _after("중동") == "중동"
chat.recommend = _saved
print("출발지 바꾸기 ok")

# 동네를 '동' 없이, 여러 곳 이어서 말해도 다 알아듣는다 (전에는 "갈마"라고 하면 같은 질문을 또 했다)
_rows = [{"dong": d, "district": g} for d, g in (("둔산동", "서구"), ("갈마동", "서구"), ("월평동", "서구"), ("봉명동", "유성구"), ("은행동", "중구"), ("대흥동", "중구"), ("중동", "동구"))]
_names = lambda m, asked=False: [n for n, _, _ in chat._said_areas(m, _rows, asked)]
for said in ("둔산/갈마/봉명 중 알려줘", "둔산 갈마 봉명", "둔산, 갈마, 봉명이요", "둔산이나 갈마나 봉명 쪽"):
    assert _names(said) == ["둔산", "갈마", "봉명"], (said, _names(said))
assert _names("갈마") == _names("갈마 쪽") == _names("난 갈마요") == ["갈마동"]
assert _names("갈마동이나 봉명동") == ["갈마동", "봉명동"] and _names("서구나 유성구") == ["서구", "유성구"]
assert _names("유성 봉명동") == ["봉명동"] and _names("중구 은행동") == ["은행동"]  # 좁혀 말한 것
assert _names("은행") == [] and _names("은행", asked=True) == ["은행동"]
for said in ("엄마랑 저녁", "국밥이나 칼국수", "문화 생활하고 먹을 데", "은행 들렀다가 점심", "아무 데나"):
    assert _names(said) == [], (said, _names(said))
# 어느 동이든 문장 속에서 '동' 없이 말해도 된다. 노포가 없는 동은 빈 목록으로 알려 준다
assert _names("난 갈마 갈래") == _names("갈마 국밥") == ["갈마동"] and _names("중동요") == ["중동"]
assert chat._said_areas("도안", _rows, False) == [("도안동", [], [])] and _names("노은 쪽 칼국수") == ["노은동"]
for said in ("가장 가까운 데", "혼자 식사 하기 좋은 데", "중동요리", "대화 나누기 좋은 데", "산성 구경하고"):
    assert _names(said) == [] and _names(said, asked=True) == [], (said, _names(said, asked=True))
assert _names("성남에서 왔어") == []
for dong in chat.CITY_DONGS:
    if dong == "궁동":
        continue  # 별칭 "궁동"(궁동·어은동)으로 따로 알아듣는다
    assert _names(dong, asked=True) == [dong], dong
    if len(dong) > 2:
        assert _names(dong[:-1], asked=True) == [dong] or dong[:-1] in {n for n, _, _ in chat.ALIASES}, dong
print("동네 여러 곳 ok")

# AI 가 노포 없는 동을 비슷한 동으로 바꿔 적어도(도안동 → 도룡동) 손님이 말한 동을 따른다
_saved = chat._geocode, chat._decide_after_place
chat._geocode = lambda n: {"name": n, "lat": 36.32, "lng": 127.34, "dong": n, "daejeon": True}
chat._decide_after_place = lambda req, state, rows, message, p: p
_shops = [{"dong": "봉명동", "district": "유성구", "name": "가", "lat": 36.36, "lng": 127.34}, {"dong": "도룡동", "district": "유성구", "name": "나", "lat": 36.38, "lng": 127.38}]
def _heard(message, ai_dong):
    p = chat.parse("", _shops) | {"by_ai": True, "dongs": [(ai_dong, "유성구")]}
    return chat._decide_message({}, chat.new_state(), _shops, message, p)
p = _heard("도안동", "도룡동")
assert not p["dongs"] and p["spot_area"]["dong"] == "봉명동", p
assert _heard("도룡 쪽", "도룡동")["dongs"] == [("도룡동", "유성구")]
assert _heard("도안동에서 출발해서 봉명동에서 먹을래", "봉명동")["dongs"] == [("봉명동", "유성구")]
chat._geocode, chat._decide_after_place = _saved
print("AI 가 바꿔 적은 동 ok")

# 노포가 없는 동이라는 설명은 AI ② 가 말을 바꿔도 남는다
_saved = chat.all_confirmed, chat.for_chat, chat._decide, chat.speak
chat.all_confirmed, chat.for_chat = (lambda: []), (lambda user_id: {"disliked": set()})
chat._decide = lambda req, state, rows: ({"type": "question", "message": "기본", "state": state, "_options": [1], "_note": "관저동엔 노포가 없어유."}, "")
chat.speak = lambda resp, *a: resp.update(message="AI 말")
assert chat.handle({})["message"] == "관저동엔 노포가 없어유. AI 말"
chat.all_confirmed, chat.for_chat, chat._decide, chat.speak = _saved
print("안내 문장 지키기 ok")

# 동네 바꾸기: 새 동네를 안 말했으면 어느 동네인지 묻고, 음식은 기억한다
for text in ("동네를 바꾸고 싶어", "다른 동네 추천해줘", "다른 동네로 바꿀래", "여기 말고", "이 동네 별로야", "지역 변경", "다른 데로 갈래"):
    s = chat.new_state() | {"phase": "result", "menus": ["국밥"], "area": {"district": "유성구", "dong": "봉명동"}, "asked": ["first", "area"]}
    r, _ = chat._decide({"message": text}, s, [])
    assert r["state"]["pending"] == "area" and not r["state"]["area"]["dong"] and r["state"]["menus"] == ["국밥"], text
for text in ("동네 분위기 좋은 데", "국밥으로 바꿔줘", "다른 음식 먹을래", "다른 집 보여 줘", "그 동네 맛집"):
    assert not chat._has(chat.CHANGE_AREA, text), text
s = chat.new_state() | {"area": {"district": "유성구", "dong": "봉명동"}}
assert chat._wants_other_area(s, "다른 데 추천해줘")  # 추천 전
assert not chat._wants_other_area(s | {"phase": "result"}, "다른 데 보여 줘")  # 추천 뒤에는 다른 가게
assert not chat._wants_other_area(chat.new_state(), "다른 데 추천해줘")
assert chat._decide({"message": "처음부터 다시 할래"}, s, [])[0]["state"] == chat.new_state()
# 맞는 집이 없으면 무엇 때문인지 말하고, AI 가 바꾸지 못한다
_shop = {"dong": "봉명동", "district": "유성구", "category": "한식", "menu_keyword": "국밥", "tag_names": []}
s = chat.new_state() | {"area": {"district": "유성구", "dong": "봉명동"}, "menus": ["냉면"]}
_saved = chat._excluded, chat._closed_at
chat._excluded, chat._closed_at = (lambda s, r: False), (lambda r, w: True)
_items = [{"nopo": {"dong": "어은동"}, "widened": "거리"}]
assert chat._none_note(s, [_shop], _items).startswith("봉명동엔 냉면 노포가 없어유. 대신 어은동에서"), chat._none_note(s, [_shop], _items)
assert "1곳 있는데 지금 문 연 데가 없어유" in chat._none_note(s | {"menus": ["국밥"]}, [_shop], _items)
chat._excluded, chat._closed_at = _saved
print("동네 바꾸기·없다고 말하기 ok")
