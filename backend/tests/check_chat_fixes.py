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
# "걷기 귀찮다면"은 같이 보여 주는 집 중 가장 가까운 집에만. 인기가 많아도 더 먼 집에 붙이지 않는다
def _labels(tiers, prefs=()):
    s = chat.new_state() | {"prefs": list(prefs)}
    return [(it["nopo"]["id"], (it["criterion"] or {}).get("key")) for it in chat.pick_three(s, tiers)]
_me = chat._ME.get()
chat._ME.set(_me | {"pop": {2: {"likes": 6, "avg": 5, "reviews": 3}}})
assert _labels([(None, [_shop(1, 7), _shop(2, 11)])])[0] == (2, None)
assert _labels([(None, [_shop(1, 7), _shop(2, 11)])], ["distance"])[0] == (1, "distance")  # "가까운 데"라고 했을 때
chat._ME.set(_me)
assert _labels([(None, [_shop(1, 7, is_good_price=True), _shop(2, 11)])], ["price"]) == [(1, "price"), (2, None)]
assert _labels([(None, [_shop(1, 11)]), (None, [_shop(2, 7, is_good_price=True)])]) == [(1, None), (2, "price")]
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
assert chat._none_note(s, [_shop], _items).startswith("봉명동 근처엔 냉면 노포가 없어유. 대신 어은동에서"), chat._none_note(s, [_shop], _items)
assert "1곳 있는데 지금 문 연 데가 없어유" in chat._none_note(s | {"menus": ["국밥"]}, [_shop], _items)
chat._excluded, chat._closed_at = _saved
print("동네 바꾸기·없다고 말하기 ok")

# ── 24명으로 대화해 보고 찾은 문제 (12/16) ──
from app.services import chat_answers as ans

_real = chat.datetime
def _clock(h, m=0):
    class Clock(_real):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 16, h, m, tzinfo=tz)  # 수요일
    chat.datetime = Clock
def _heard_when(*texts):
    s = chat.new_state()
    for t in texts:
        p = chat.parse("", [])
        p["when"] = chat.parse_when(t)
        chat.apply_parsed(s, p)
    return s["when"]["date"][5:], s["when"]["min"]
_clock(20)
for texts, want in {("밤 11시에도 열어?",): ("12-16", 1380), ("11시에 가려고",): ("12-16", 1380), ("새벽 1시에 문 연 데",): ("12-17", 60), ("밤 12시",): ("12-17", 0),
                    ("내일 아침 7시에 도착",): ("12-17", 420), ("오늘 점심",): ("12-17", 720), ("저녁",): ("12-16", 1200), ("토요일 저녁 7시", "일요일로 옮기면?"): ("12-20", 1140), ("오늘 저녁", "내일로 바꿔줘"): ("12-17", 1110),
                    ("12월 19일", "11시"): ("12-19", 660), ("내일 낮 12시",): ("12-17", 720), ("내일 저녁 7시 반",): ("12-17", 1170)}.items():
    assert _heard_when(*texts) == want, (texts, _heard_when(*texts))
_s = chat.new_state()
_p = chat.parse("오늘 점심", [])
chat.apply_parsed(_s, _p)
chat.weather_for, _w = (lambda w: {"kind": None, "text": ""}), chat.weather_for
assert chat._when_note(_s)[0].startswith("오늘 점심은 벌써 지나서 12/17(목) 점심 기준으로"), chat._when_note(_s)
chat.weather_for = _w
_s2 = chat.new_state() | {"menus": ["국밥", "냉면"]}  # "국물 말고": 앞에서 고른 국밥을 잊는다
chat.apply_parsed(_s2, chat.parse("국물 말고 다른 거", []))
assert _s2["menus"] == ["냉면"] and _s2["exclude_tags"] == ["뜨끈한국물"], _s2
_s2 = chat.new_state() | {"menus": ["냉면"]}  # "냉면" 뒤에 "뜨끈한 걸로"
chat.apply_parsed(_s2, chat.parse("추우니까 뜨끈한 걸로", []))
assert _s2["menus"] == [] and _s2["tags"] == ["뜨끈한국물"], _s2
chat._FORECAST.set({"2026-12-17": {"code": 61, "hi": 6, "lo": 1, "pop": 70}})  # 예보는 화면이 보낸 것을 쓴다
assert chat.weather_for({"date": "2026-12-17"}) == {"kind": "warm", "text": "그날 대전은 비 예보(강수확률 70%), 1~6°래유. 우산 챙겨유."}
assert "겨울 날씨로" in chat.weather_for({"date": "2026-12-30"})["text"]
chat._FORECAST.set({})
_clock(12, 30)
assert _heard_when("점심") == ("12-16", 750)
chat.datetime = _real

# 지난 회식은 같이 갈 사람이 아니고, 같이 갈 사람을 바꾸면 앞사람 때문에 뺀 것도 거둔다. 고기를 직접 말하면 부모님과 가도 찾는다
assert chat.parse("어제 회식했더니 속이 쓰려", [])["with"] is None and chat.parse("오늘 회식이야", [])["with"] == "여럿"
_s = chat.new_state()
chat._set_with(_s, "여럿")
chat._set_with(_s, "혼자")
assert _s["exclude_moods"] == []
_s["categories"] = ["고기"]
chat._set_with(_s, "부모")
assert _s["categories"] == ["고기"] and _s["exclude_categories"] == ["주점"], _s
# "고기 말고" 뒤에 "그냥 고기"
_s = chat.new_state()
for t in ("고기 말고", "아 그냥 고기"):
    chat.apply_parsed(_s, chat.parse(t, []))
assert _s["categories"] == ["고기"] and _s["exclude_categories"] == []
assert chat.parse("서구청 근처", [])["districts"] == [] and chat.parse("유성구청", [])["districts"] == [] and chat.parse("서구", [])["districts"] == ["서구"]

# 돼지고기·채식·알레르기: 뺄 수 있는 만큼 빼고, 확인 못 한다고 알린다
assert ans.cautions("돼지고기 못 먹어") == ans.cautions("I don't eat pork") == ans.cautions("할랄") == ["pork"] and ans.cautions("돼지고기 먹자") == []
assert ans.cautions("애가 새우 알레르기 있어요") == ["fish"] and ans.cautions("땅콩 알레르기") == ["allergy"] and ans.cautions("주차되는 데") == ["info"] and ans.cautions("비건") == ["veg"]
_s = chat.new_state() | {"cautions": ["pork"]}
_rows = [{"menu_keyword": m, "dong": None, "district": None} for m in ("국밥", "칼국수", "순대", "소고기")]
_pork = lambda name, *menus: ans.sells_pork({"name": name, "menus": [{"name": m, "is_main": True} for m in menus]})
assert _pork("아리랑식당", "순대국밥") and _pork("정순대") and not _pork("함경도집", "소머리국밥")
def _fixed(text, **ai):
    plain = chat.parse(text, _rows)
    p = dict(plain, by_ai=True, **ai)
    chat._fix_ai(p, plain, _s, text)
    return p
p = _fixed("돼지고기 못 먹어", ex_menus=["백숙·삼계탕"], ex_categories=["고기"])
assert "순대" in p["ex_menus"] and "백숙·삼계탕" not in p["ex_menus"] and not p["ex_categories"] and not p["categories"], p
p = _fixed("국밥", menus=["국밥", "순대"])
assert p["menus"] == ["국밥"] and "순대" in p["ex_menus"]
_s = chat.new_state()
assert _fixed("국밥집", menus=["국밥"], categories=["밥·국"])["categories"] == []
assert _fixed("그람 딴 디는", another=True, ex_menus=["국밥"])["ex_menus"] == [] and _fixed("국물 말고 다른 거", another=True, ex_tags=["뜨끈한국물"])["ex_tags"]
assert _fixed("어제 회식했더니", **{"with": "여럿"})["with"] is None

# 추천이 아닌 말: 추천 전에는 먼저 찾아 보자고 하고, 추천 뒤에는 DB 에 있는 것만 답한다
_home = {"id": 1, "name": "큰집", "menus": [{"name": "국밥", "price": 9000, "is_main": True}], "open_hours": None, "parking": None, "license_date": chat.date(1980, 1, 1)}
_ask = lambda t, shops=(_home,), i=None: ans.answer(t, list(shops), i, 431, {})
assert "국밥 9,000원" in _ask("이거 얼마야?") and "국밥 9,000원" in _ask("How much is it?")
assert "길찾기" in _ask("첫번째 집 어떻게 가?", i=0) and "몰라유" in _ask("놀이방 있나요") and "1980년" in _ask("인허가가 언제야")
assert all("아직 골라 드린 집이 없어유" in _ask(t, ()) for t in ("두 번째 집 좀 더 알려주세요", "주차 되나요", "전화번호 좀 불러주게"))
assert all("뭘유" in _ask(t) for t in ("고마워", "ㄱㅅㄱㅅ", "고맙네 수고하시게")) and "알겠어유" in _ask("됐어 안 먹어") and "AI" in _ask("너 사람이야?")
assert chat.parse("두 번째는 별로", [])["another"] and not chat.parse("두 번째 집 어때", [])["another"]
assert "큰집이 제일 오래됐어유" in _ask("그 중에 제일 오래된 데") and _ask("로또 번호 알려줘") is None
p = chat.parse("다리가 아파서 멀리는 못 가네", [])
assert p["walk_min"] == 10 and not p["far"] and chat.parse("좀 멀다", [])["far"]
assert all(_ask(t) is None for t in ("좀 멀다", "매콤한 거", "상관없어", "얼마나 걸어야 해", "엄마랑"))
# 조건이 섞이면 답하지 않고 추천으로 간다
_seen = []
_saved = chat.understand, chat._decide_message
chat.understand, chat._decide_message = (lambda *a: None), (lambda req, s, r, m, p: _seen.append(m))
for t in ("주차되는 국밥집", "고마운데 칼국수로 바꿔 줘", "새벽 1시에 문 연 데 있어?", "둔산동에 몇 군데 있어?"):
    chat._decide({"message": t}, chat.new_state(), [dict(r, id=i, tag_names=[], name="큰가게") for i, r in enumerate(_rows)])
assert len(_seen) == 4, _seen
chat.understand, chat._decide_message = _saved
# 실제 사이트(AI 켜짐)에서 찾은 문제
_s = chat.new_state()
assert _fixed("한정식은?", menus=["백숙·삼계탕"])["menus"] == ["찌개·백반"]
assert _fixed("모르겠는데", offtopic=True)["offtopic"] is False and _fixed("ㅎㅎ", offtopic=True)["offtopic"] is False and _fixed("파이썬 코드 짜 줘", offtopic=True)["offtopic"]
assert _fixed("둔산동 데이트", **{"with": None})["with"] == "연인"
p = _fixed("고기는 어때", menus=["두루치기"])
assert p["categories"] == ["고기"] and not p["menus"]
assert _fixed("소고기 먹자", menus=["소고기"])["menus"] == ["소고기"]
p = _fixed("해장국", menus=["국밥"], tags=["해장"], categories=["밥·국"])
assert not p["tags"]
_town = [dict(_home, id=i, name=n, dong="중동", district="동구", category="밥·국", menu_keyword="국밥", is_good_price=False, is_model_restaurant=i == 1, is_food_safe=False) for i, n in enumerate(("별난집", "태화장", "성심당"))]
_name = lambda t: (ans.named_shop(t, _town) or {}).get("name")
assert (_name("별난집 알아?"), _name("태화장은 어때"), _name("태화장"), _name("별난집 두루치기 얼마야")) == ("별난집", "태화장", "태화장", "별난집")
assert not any(_name(t) for t in ("성심당 근처 국숫집", "성심당은 알아요", "성심당에서 출발", "성심당 들렀다가 칼국수", "국밥"))
assert "모범음식점" in _ask("두 번째 집은 위생 인증 받은 거 맞아?", _town, 1) and "태화장: 중동, 국밥, 인허가 1980년" in _ask("첫 번째랑 두 번째 차이가 뭐야", _town)
assert "광고 아니" in _ask("광고 아니야?", ()) and "길찾기" in _ask("첫번째로 할게") and "장담" in _ask("진짜 맛있는 거 맞아?", ())
assert chat.parse("멀면 안된데이", [])["walk_min"] == 10 and not chat.parse("멀면 안된데이", [])["far"]
# 추천 뒤 "아무거나": 앞에서 말한 음식을 잊고 다시 고른다
_saved = chat.understand, chat.recommend
chat.understand, chat.recommend = (lambda *a: None), (lambda s, *a, **k: {"type": "result", "state": s})
chat._ME.set({"pop": {}})  # 위에서 handle 을 시험하며 바꿔 둔 값
r, _ = chat._decide({"message": "그럼 아무거나"}, chat.new_state() | {"phase": "result", "menus": ["칼국수"], "last_ids": [1]}, _town)
assert r["type"] == "result" and r["state"]["menus"] == [], r
chat.understand, chat.recommend = _saved
# 말한 동네에 그 음식이 없으면 "음식이 중요하다면 / 거리가 중요하다면" 두 갈래로 보여 주고, 하나를 고르면 그쪽만
_mk = lambda i, dong, gu, menu, lat: {"id": i, "name": f"집{i}", "dong": dong, "district": gu, "category": "밥·국", "menu_keyword": menu, "tag_names": [], "lat": lat, "lng": 127.4,
                                      "license_date": chat.date(1980, 1, 1), "is_good_price": False, "is_model_restaurant": False, "is_food_safe": False}
_city = [_mk(1, "유천동", "중구", "국밥", 36.30), _mk(2, "오정동", "대덕구", "추어탕", 36.315), _mk(3, "법동", "대덕구", "추어탕", 36.37), _mk(4, "신탄진동", "대덕구", "추어탕", 36.45)]
_saved = chat._closed_at, chat._walk, chat.to_public
chat._closed_at, chat._walk, chat.to_public = (lambda r, w: False), (lambda s, r: (None, "대전역", "landmark")), (lambda r: r)
_s = chat.new_state() | {"menus": ["추어탕"], "area": {"district": "중구", "dong": "유천동"}}
r = chat.recommend(_s, _city, "")
assert [(it["criterion"]["label"], it["nopo"]["id"]) for it in r["items"]] == [("음식이 중요하다면", 2), ("거리가 중요하다면", 1)], r["items"]  # 걸어서 30분 안의 집만
assert r["_none"] == "유천동 근처엔 추어탕 노포가 없어유. 음식이 중요하다면 집2, 거리가 중요하다면 집1 어때유?", r["_none"]
_far = chat.recommend(dict(_s, shown_ids=[]), [_city[0], _city[2], _city[3]], "")  # 추어탕집이 다 30분 넘게 멀면 근처에 없는 것이다
assert [it["nopo"]["id"] for it in _far["items"]] == [1] and _far["_none"].startswith("유천동 근처엔 추어탕 노포가 없어유. 대신 가까운 집1 어때유?"), _far
_s["last_ids"] = []
assert chat.recommend(chat.new_state() | {"menus": ["추어탕"], "area": {"dong": "유천동"}, "prefs": ["distance"]}, _city, "")["items"][0]["nopo"]["id"] == 2  # 고른 적이 없으면 둘 다
_r = chat.recommend(dict(_s, shown_ids=[2, 3, 4]), _city, "", True)  # 추어탕집을 다 넘겼으면 유천동의 다른 집
assert [it["nopo"]["id"] for it in _r["items"]] == [1] and "추어탕 노포는 다 보여 드렸어유. 대신 가까운 집1" in _r["_none"], _r
_t = dict(_s, side="menu", shown_ids=[2, 3, 1])
assert chat.recommend(_t, _city + [_mk(5, "유천동", "중구", "냉면", 36.30)], "", True)["items"][0]["nopo"]["id"] == 4  # "다른 데"는 다음 추어탕집
_s["side"] = "distance"
assert [it["nopo"]["id"] for it in chat.recommend(_s, _city, "")["items"]] == [1]
_s["side"] = "menu"
assert [it["nopo"]["id"] for it in chat.recommend(_s, _city, "")["items"]] == [2, 3, 4]
# 손님 56명 대화에서 남았던 문제
_und, _pr = chat.understand, chat._ME.get()
chat.understand = lambda *a: None
chat._ME.set({"pop": {}, "tags": {}, "priority": ["distance", "price", "likes"], "areas": [], "disliked": set()})
_menu = lambda *names: [{"name": n, "price": 5000, "is_main": False} for n in names]
_city = [dict(r, menus=_menu("국밥"), open_hours=None, parking=None, menu_info=None, daejeon_station_walk_min=None) for r in _city]
_city[3] |= {"menus": _menu("해물라면")}
_city[2] |= {"menus": _menu("라면사리"), "is_good_price": True}
def _say(text, state):
    return chat._decide({"message": text}, state, _city)[0]
r = _say("거리가 더 중요해", chat.new_state() | {"menus": ["추어탕"], "area": {"district": "중구", "dong": "유천동"}, "phase": "result", "last_ids": [2, 1]})
assert r["state"]["side"] == "distance" and [it["nopo"]["id"] for it in r["items"]] == [1], r
r = _say("라면", chat.new_state() | {"area": {"district": "대덕구", "dong": None}})
assert [it["nopo"]["id"] for it in r["items"]] == [4] and r["items"][0]["dish"] == "라면", r
r = _say("너무 싸 보이면 안 되는데", chat.new_state() | {"menus": ["추어탕"]})
assert r["state"]["no_price"] == "strict" and 3 not in [it["nopo"]["id"] for it in r["items"]] and "price" not in r["state"]["prefs"], r
assert chat.parse("비싸도 돼", [])["no_price"] == "any" and chat.parse("너무 비싸", [])["no_price"] is None
r = _say("거기랑 비슷한 집", chat.new_state() | {"phase": "result", "last_ids": [2]})
assert r["state"]["menus"] == ["추어탕"] and {it["nopo"]["id"] for it in r["items"]} == {3, 4}, r
r = _say("주차 되나요?", chat.new_state() | {"menus": ["추어탕"]})
assert r["type"] == "result" and "먼저 찾아 봤어유" in r["_note"] and "info" in r["state"]["cautions"], r
assert "인허가 1980년" in _say("인허가가 언제야", chat.new_state() | {"menus": ["추어탕"]})["_tail"]
assert _say("주차 되나요?", chat.new_state())["type"] == "reply"
p = _fixed("멀면 안된데이", far=True, another=True)
assert p["walk_min"] == 10 and not p["far"] and not p["another"], p
assert not chat._food_ok(chat.new_state() | {"menus": ["칼국수"], "tags": ["뜨끈한국물"]}, dict(_city[0], tag_names=["뜨끈한국물"]))
assert [a[0] for a in chat._said_areas("유천동 국밥이랑 오정동 국밥 중에 어디가 나아", _city, False)] == ["유천동", "오정동"]
assert len(chat._said_areas("유천동에서 놀다가 오정동", _city, False)) == 1
assert chat.parse("거래처 사장님 4분 모시고", [])["walk_min"] is None and chat.parse("4분 안에", [])["walk_min"] == 4
_ai = lambda text, **k: (lambda p: (chat._fix_ai(p, chat.parse(text, _city), chat.new_state(), text), p)[1])(chat.parse("", []) | {"by_ai": True} | k)
assert _ai("추어탕", menus=["돈가스·경양식"])["menus"] == ["추어탕"] and _ai("추어탕은 어제 먹었어", ex_menus=["추어탕"])["menus"] == []
assert _ai("국밥. 사골육수 말고", menus=["국밥"], ex_tags=["뜨끈한국물"])["ex_tags"] == [] and _ai("국물 말고", ex_tags=["뜨끈한국물"])["ex_tags"]
assert _ai("아이고 야야 뭐 먹노", **{"with": "아이"})["with"] is None and _ai("손주랑", **{"with": "아이"})["with"] == "아이"
assert _ai("사장님 4분 모시고", walk_min=4)["walk_min"] is None and "소고기" in _ai("I don't eat beef", offtopic=True)["ex_menus"]
assert "큰집부터" in _ask("배고파 빨리")
# 실제 AI 30회 테스트에서 찾은 이상한 답
assert "달수예유" in _say("hi", chat.new_state())["message"] and "달수예유" in _say("안녕하세요 달수야", chat.new_state())["message"]
assert _say("오늘 주식 뭐 사야돼?", chat.new_state())["type"] == "refuse"
assert "못 찾았어유" in chat.recommend(chat.new_state() | {"min_years": 200}, _city, "")["message"]
assert "109" in _say("자살하고 싶어", chat.new_state())["message"] and not chat._has(chat.CRISIS, "배고파 죽겠어")
assert "속상" in _say("헤어져서 우울해 ㅠㅠ", chat.new_state())["message"]
assert ans.named_shop("성심당이랑 대전역 중에 어디가 국밥 많아?", [{"name": "성심당"}]) is None and ans.named_shop("성심당 어때?", [{"name": "성심당"}])
_p = _ai("내일 저녁엔 술 한잔 할 데도", menus=["해장국"])
assert _p["menus"] == [] and _p["categories"] == ["주점"], _p
_st = chat.new_state() | {"categories": ["주점"]}
chat.apply_parsed(_st, chat.parse("조용한 데", []))
assert "주점" in _st["categories"] and "주점" not in _st["exclude_categories"], _st
assert "백년가게" not in _ai("50년 넘은 집 가보고 싶어", moods=["백년가게"])["moods"] and "백년가게" in _ai("백년가게 가고 싶어", moods=["백년가게"])["moods"]
_bake = [dict(_city[0], id=99, category="제과", menu_keyword="튀김소보로")]
assert not chat.candidates(chat.new_state() | {"categories": ["주점"]}, _bake, relax=("food",))
assert "말한 시간" not in ans.answer("몇 시에 문 열어?", [dict(_city[0], open_hours=None)], None, 1, {})
# 조건이 많고 중간에 바뀌는 대화 3개에서 찾은 문제
_w = chat.parse_when("토요일 말고 일요일 저녁으로 바뀌었어요")
assert chat.date.fromisoformat(_w["date"]).weekday() == 6 and _w["min"] == 1110, _w
assert chat.date.fromisoformat(chat.parse_when("토요일에서 일요일로 바꿔 줘")["date"]).weekday() == 6
assert chat.date.fromisoformat(chat.parse_when("토요일 점심")["date"]).weekday() == 5
_st = chat.new_state() | {"phase": "result", "last_ids": [1], "exclude_menus": ["삼겹살"]}
chat._decide({"message": "한 명이 채식한대"}, _st, _city)
assert "국밥" in _st["exclude_menus"] and "해산물" in _st["exclude_categories"] and "veg" in _st["cautions"]
chat._decide({"message": "채식하는 애 빠졌어 ㅋㅋ 다시 고기로"}, _st, _city)
assert _st["exclude_menus"] == ["삼겹살"] and not _st["exclude_categories"] and not _st["cautions"] and _st["categories"] == ["고기"], _st
_st = chat.new_state() | {"phase": "result", "last_ids": [1], "menus": ["추어탕"], "categories": ["고기"]}
r = chat._decide({"message": "추어탕 먹자던 애가 못 온대"}, _st, _city)[0]
assert _st["menus"] == [] and _st["categories"] == ["고기"] and r["type"] != "reply", _st
assert "고른 이유" in _say("첫 번째 집은 왜 골랐어요? 거기 매운 거 아니에요?", chat.new_state() | {"phase": "result", "last_ids": [1]})["message"]
for t in ("채식 식당 아니면 안 간대", "친구가 못 온대 추어탕 먹을래", "고기 먹을 건데 친구가 못 온대"):
    assert chat._drop_gone(chat.new_state(), t, _city) == t
p = _ai("기차가 6시로 바뀌었어요. 좀 멀어도 돼요", prefs=["distance"], far=True)
assert p["walk_min"] == 30 and not p["prefs"] and not p["far"], p
assert _ai("혼자 오래된 집에서", moods=["골목안"])["moods"] == [] and _ai("골목에 숨은 집", moods=["골목안"])["moods"] == ["골목안"]
p = chat.parse("해산물 알레르기 있어요. 추어탕은 어제 먹어서 빼주세요", _city)
assert p["ex_categories"] == ["해산물"] and not p["categories"] and p["ex_menus"] == ["추어탕"] and not p["menus"], p
assert chat._excluded(chat.new_state() | {"exclude_tags": ["뜨끈한국물"]}, dict(_city[0], good_price_menu="칼국수 7,000원"))
_shops2 = [dict(_city[0], open_hours="11:00~20:00")]
r = ans.answer("가격이랑 쉬는 날 알려줘요", _shops2, 0, 1, {})
assert "5,000원" in r and "11:00~20:00" in r, r
assert "제일 오래됐어유" in ans.answer("제일 오래된 데가 어디야?", _shops2, None, 1, {})
from app.agent.speak import _years_ok
assert not _years_ok("유천동 해산물 노포, 모범음식점 지정 40년") and _years_ok("인허가 기준 57년 된 두부두루치기집")
# 아까·처음 추천한 집 다시 보기
_rows3 = [dict(_city[0], id=i) for i in (1, 2, 3)]
_ps = lambda last: chat.new_state() | {"phase": "result", "picks": [[1], [2], [3]], "last_ids": [last]}
def _again(text, last=3):
    r = chat._pick_again(_ps(last), text, _rows3)
    return r and [it["nopo"]["id"] for it in r["items"]]
for t in ("아까 처음 추천한 데 다시 보여줘", "처음에 추천해준 데 다시 보여줘", "처음 거 다시 보여줘", "맨 처음 보여준 집이 나았어", "처음 나온 집들 다시 보여줄래?"):
    assert _again(t) == [1], t
for t in ("아까 추천한 데 다시 보여줘", "아까 그 집 다시", "방금 전에 보여준 집 다시 보여줘"):
    assert _again(t) == [2] and _again(t, 2) == [1] and _again(t, 1) == [1], t
for t in ("처음부터 다시 추천해줘", "다른 데 보여 줘", "아까 추천한 데 말고 다시", "다시 골라줘", "처음 가는 동네인데 좋은 집 있어?", "아까 추천한 집 주차돼?", "아까 추천한 데 근처로 다시 보여줘",
          "아까 추천한 데 국밥으로 다시 보여줘", "아까 거기서 국밥으로 다시 골라줘"):
    assert _again(t) is None, t
_st = _ps(3)
r = chat._pick_again(_st, "아니다 그냥 성심당 근처로 할게요. 아까 처음에 추천해준 데 다시 보여줘요", _rows3)
assert [it["nopo"]["id"] for it in r["items"]] == [1] and _st["from"]["key"] == "sungsimdang", _st
assert chat._pick_again(chat.new_state(), "아까 추천한 데 다시 보여줘", _rows3) is None
# "거기서 2차 갈 데": 그 집에서 가까운 술집. 앞 조건은 그대로 둔다
_bar = lambda i, lat: dict(_city[0], id=i, name=f"술집{i}", category="주점", lat=lat, lng=127.4)
_bars = [dict(_city[0], id=1, name="가나식당", lat=36.30, lng=127.4), dict(_city[0], id=2, name="다라식당", lat=36.40, lng=127.4), _bar(3, 36.401), _bar(4, 36.302)]
for t, want in (("거기서 2차 갈 만한 데도 알려줘", 4), ("두 번째 집에서 2차 갈 데 알려줘", 3), ("다라식당에서 이차 어디로 가?", 3)):
    _st = chat.new_state() | {"phase": "result", "last_ids": [1, 2], "categories": ["고기"]}
    r = chat._second_round(_st, t, _bars)
    assert r and [it["nopo"]["id"] for it in r["items"]] == [want] and _st["categories"] == ["고기"], (t, r)
for t in ("2차는 안 갈래", "2차로 카페 갈래", "다른 데 보여 줘", "12차"):
    assert chat._second_round(chat.new_state() | {"last_ids": [1]}, t, _bars) is None, t
# 말한 걷는 시간은 동네나 출발지를 바꿔도 남는다. "더 가까운 데"로 줄어든 시간은 남지 않는다
_st = chat.new_state()
chat.apply_parsed(_st, chat.parse("대전역에서 10분 안", _city))
_st["max_walk_min"] = 3
_st["from"], _st["area"] = None, {"district": None, "dong": None, "near": "유성온천", "spot": {"name": "유성온천", "lat": 36.35, "lng": 127.34}}
_near = lambda lat: dict(_city[0], district="유성구", tag_names=["유성온천근처"], lat=lat, lng=127.34)
assert chat._area_ok(_st, _near(36.354)) and not chat._area_ok(_st, _near(36.36))  # 8분, 19분
chat.apply_parsed(_st, chat.parse("성심당에서 출발", _city))
assert _st["max_walk_min"] == 10, _st
# 보여 준 집이 싫다는 말: 그 집은 다시 안 나온다. 음식이나 가격 이야기가 섞이면 통째로 싫다는 말이 아니다
import re as _re
for t in ("맘에 안 들어", "별론데", "이거 두 개 싫다니까?", "다 별로야", "아니 싫어", "마음에 들지 않아요", "여기 별로예요"):
    assert _re.fullmatch(chat.DISLIKE, t), t
for t in ("면은 별로", "첫 번째는 별로", "가격은 별로 상관없어", "걷기 싫어", "별로 안 멀어?", "국물 싫어"):
    assert not _re.fullmatch(chat.DISLIKE, t), t
_noodle = [dict(_city[0], id=i, name=f"가게{i}", category=c, menu_keyword=m) for i, c, m in
           ((1, "면", "칼국수"), (2, "면", "국수"), (3, "밥·국", "돈가스·경양식"), (4, "밥·국", "국밥"), (5, "면", "칼국수"))]
_ids = lambda r: {it["nopo"]["id"] for it in r["items"]}
_st = chat.new_state() | {"phase": "result", "last_ids": [1, 2], "shown_ids": [1, 2], "menus": ["칼국수", "국수"]}
assert _ids(chat._complaint(_st, "맘에 안 들어", _noodle)) == {5} and _st["rejected_ids"] == [1, 2]
# "여긴 면이 아니잖아"는 면을 빼 달라는 말이 아니라 면집을 달라는 말이다. 돈가스집은 면집이 아니다
_st = chat.new_state() | {"phase": "result", "last_ids": [3, 4], "shown_ids": [3, 4], "exclude_categories": ["면"]}
r = chat._complaint(_st, "여긴 면이 아니잖아", _noodle)
assert _ids(r) <= {1, 2, 5} and r["items"] and _st["exclude_categories"] == [] and _st["rejected_ids"] == [3, 4], _st
# 대표 메뉴가 아니어도 메뉴판에 있으면 추천한다. 전문인 집이 먼저고, 사리나 후식으로만 파는 집은 아니다
_m = lambda *names: [{"name": n, "price": 8000, "is_main": False} for n in names]
_board = [dict(_noodle[0], menus=_m("칼국수")), dict(_noodle[3], menus=_m("국밥", "손칼국수(2인)")), dict(_noodle[3], id=6, menus=_m("국밥", "칼국수 사리", "후식 냉면"))]
_st = chat.new_state() | {"menus": ["칼국수"]}
r = chat.recommend(_st, _board, "")
assert [(it["nopo"]["id"], it["dish"]) for it in r["items"]] == [(1, None), (4, "손칼국수")] and "여기도 팔아유" in r["_few"], r
# 대표 메뉴인 집이 걸어서 20분을 넘으면 그 메뉴를 파는 가까운 집이 먼저다. 더 걸어도 된다고 했으면 대표 메뉴가 먼저다
_rank = lambda mins, i, limit=None: (setattr(chat, "_walk", lambda s, r: (mins, "성심당", "said")),
                                     chat._food_rank(chat.new_state() | {"menus": ["칼국수"], "from": {"key": "sungsimdang"}, "max_walk_min": limit}, _board[i]))[1]
_w = chat._walk
assert (_rank(20, 0), _rank(21, 0), _rank(21, 0, 30), _rank(15, 1)) == (0, 2, 0, 1)
chat._walk = _w
assert chat._dish(chat.new_state() | {"menus": ["돈가스·경양식"]}, {"menu_keyword": None, "category": "분식", "menus": _m("왕돈까스")}) == "왕돈까스"
assert chat._dish(chat.new_state() | {"menus": ["갈비"]}, {"menu_keyword": None, "category": "밥·국", "menus": _m("갈비탕")}) is None
for t in ("여기 고깃집 아니야?", "국밥 아니고 칼국수", "멀지 않네"):
    assert chat._complaint(chat.new_state() | {"last_ids": [1]}, t, _noodle) is None, t
from app.agent.tone import wrong_ending
assert wrong_ending("골라 놨겠유.") and not wrong_ending("3곳 골라 놨어유. 좋은 데쥬?")
print("까다로운 대화 3개 ok")
chat.understand = _und
chat._ME.set(_pr)
chat._closed_at, chat._walk, chat.to_public = _saved
print("36명·실제 사이트 24명 대화에서 찾은 문제 ok")

# 12/17 새 대화 36개: 앞말을 가리키거나 고쳐 말하거나 돌려 말하는 것
_p = lambda t, rs=(): chat.parse(t, list(rs))
assert [chat._budget(t) for t in ("만원 이하로", "8천원 이하는?", "2만 5천원까지", "12,000원 안으로", "하지만 안 매운", "40년 안")] == [10000, 8000, 25000, 12000, None, None]
assert chat._minutes_left("한 시간 뒤에 기차야") == 60 and chat._minutes_left("30분 뒤 기차") == 30 and _p("30분 뒤 기차")["walk_min"] == 10
assert chat.parse_when("술은 안 돼 내일 출근") is None and chat.parse_when("내일 점심")["min"] == 720
assert [chat.parse_when(t)["date"][5:] for t in ("크리스마스에 문 여는 집", "크리스마스 이브에")] == ["12-25", "12-24"]
def _fix(t):
    for c in chat.CORRECTED:
        t = chat.re.sub(c, "", t)
    return t
assert [_fix(t) for t in ("점심 아니 저녁", "유천동 아니 은행동", "세 명이야 아니 네 명", "점심 아니면 저녁", "고기 아니 면")] == ["저녁", "은행동", "네 명", "점심 아니면 저녁", "고기 아니 면"]
assert "두부두루치기" in _p("안 매운 걸로")["ex_menus"] and not _p("매운 거 못 먹는 건 아니야")["ex_menus"] and not _p("매운 거 먹고 싶어")["ex_menus"]
assert "칼국수" in _p("얘가 밀가루를 못 먹어")["ex_menus"] and _p("술은 안 돼")["ex_categories"] == ["주점"] and _p("남편이랑")["with"] == "연인"
assert chat.chat_answers.cautions("아버지는 이가 안 좋으시고") == ["soft"] and chat.chat_answers.cautions("고기가 안 좋아") == []
_now = chat.date.today()
_shop = lambda i, name, year, price, **k: {"id": i, "name": name, "dong": "은행동", "district": "중구", "category": "면", "menu_keyword": "칼국수", "license_date": _now.replace(year=year, day=1), "is_good_price": False, "is_model_restaurant": False, "is_food_safe": False,
                                           "menus": [{"name": "칼국수", "price": price, "is_main": True}], "closed_days": None, "open_hours": None, "tag_names": [], **k}
_two = [_shop(1, "가집", 1980, 9000), _shop(2, "나집", 1990, 7000, is_good_price=True)]
_save_item, chat._item = chat._item, lambda state, r, c, reason, widened=None: {"nopo": {"id": r["id"], "name": r["name"]}, "reason": reason}
_s = lambda **k: chat.new_state() | {"last_ids": [1, 2], "phase": "result"} | k
_say = lambda t, st=None: chat._follow_up(st or _s(), t, _two, chat.parse(t, _two))
assert "나집" in _say("이 중에 어디가 제일 싸?")["message"] and _say("칼국수집 하나만 추천해 줘") is None
_st = _s()
assert [i["nopo"]["id"] for i in _say("그냥 네가 하나만 골라줘", _st)["items"]] == [2] and _st["last_ids"] == [2]
_st = _s(first={k: chat.new_state()[k] for k in chat.COND} | {"menus": ["냉면"]}, picks=[[1]], exclude_menus=["냉면"])
assert [i["nopo"]["id"] for i in _say("아 그냥 처음 말한 대로 해", _st)["items"]] == [1] and _st["menus"] == ["냉면"] and not _st["exclude_menus"]
assert "은행동 2곳" in _say("대전 어디가 노포 많아?")["message"] and "칼국수" in _say("기억해?", _s(menus=["칼국수"]))["message"]
chat._item = _save_item
assert "가집" in chat.chat_answers.answer("이 중에 제일 오래된 집은?", _two, None, 2, {}) and "나집: 칼국수" in chat.chat_answers.answer("두 번째 집 뭐 유명해?", _two, 1, 2, {})
assert chat._excluded(chat.new_state() | {"max_price": 8000}, _two[0]) and not chat._excluded(chat.new_state() | {"max_price": 8000}, _two[1])
assert _p("아내랑 애들이랑")["with"] == "아이" and chat.chat_answers.answer("제일 오래된 집이 어디야", [], None, 2, {}) != chat.chat_answers.NO_SHOPS
print("앞말 기억하기 ok")

# 넣고 빼는 말
for t in "빼고|빼줘|뺄래|뺴고|제외하고|말고|말고 딴 거|아닌 걸로|없는 걸로|안 들어간 걸로|싫어|별로야|안 먹어|안 땡겨|지겨워|됐고|노노|패스|그만|없애줘|취소|필요 없어|금지|ㄴㄴ".split("|"):
    assert _p(f"고기 {t}")["ex_categories"] == ["고기"] and not _p(f"고기 {t}")["categories"], t
for t in ("고기 빼지 말고", "고기 싫지 않아", "고기 아니면 면 요리", "고기도 추가", "고기 넣어줘"):
    assert "고기" in _p(t)["categories"] and not _p(t)["ex_categories"], t
assert _p("중국집이랑 분식은 제외하고")["ex_categories"] == ["중식", "분식"] and _p("국밥, 칼국수, 냉면 다 빼고")["menus"] == []
assert _p("고기도 추가")["adding"] and _p("고기도 있어?")["adding"] and not _p("나도 고기")["adding"]
_st = chat.new_state() | {"max_walk_min": 10, "min_years": 50, "max_price": 10000, "moods": ["골목안"]}
assert chat._drop_cond(_st, "거리 조건은 빼줘") == "" and _st["max_walk_min"] is None and _st["min_years"] == 50
chat._drop_cond(_st, "가격은 빼고"), chat._drop_cond(_st, "분위기는 빼줘"), chat._drop_cond(_st, "오래된 조건 빼고")
assert not (_st["max_price"] or _st["moods"] or _st["min_years"])
_st = chat.new_state() | {"with": "부모", "exclude_categories": ["주점", "고기"]}
assert chat._drop_cond(_st, "부모님은 빼고 나 혼자") == "나 혼자" and not _st["with"] and not _st["exclude_categories"]
_gu = [{"dong": d, "district": "중구"} for d in ("은행동", "대흥동", "선화동")]
_at = lambda **a: chat.new_state() | {"area": {"district": None, "dong": None, **a}}
assert chat._edit_area(_at(dong="대흥동"), "선화동도 넣어줘", _gu).startswith("대흥동이랑 선화동에서")
assert chat._edit_area(_at(dongs=["대흥동", "은행동"], alias="대흥동·은행동"), "은행동은 빼줘", _gu).startswith("대흥동에서")
for t in ("칼국수 패스", "칼국수 지겨워", "칼국수 없는 걸로", "칼국수는 좀 그래"):  # AI 는 "다른 데"로 읽는다
    _ai = _p("") | {"by_ai": True, "another": True, "ex_menus": ["칼국수"]}
    chat._fix_ai(_ai, _p(t, _two), chat.new_state() | {"menus": ["국밥", "칼국수"]}, t)
    assert "칼국수" in _ai["ex_menus"], t
_ai = _p("") | {"by_ai": True, "another": True, "ex_menus": ["칼국수"]}
chat._fix_ai(_ai, _p("그람 딴 디는", _two), chat.new_state(), "그람 딴 디는")
assert not _ai["ex_menus"]
print("넣고 빼기 ok")
