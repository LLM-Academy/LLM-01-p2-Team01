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
