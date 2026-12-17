"""날씨 한마디 시험. backend 폴더에서: python -m tests.check_weather
ai 를 붙이면 환경변수 LLM_API_KEY 로 실제 문장도 만들어 본다(돈이 조금 든다)."""

import json
import re
import sys
from datetime import datetime

from app.agent import weather as ai
from app.services import weather as svc

D = datetime
assert svc.slot_of(D(2026, 12, 17, 6, 59))[:2] == ("2026-12-16-21", 21)
assert svc.slot_of(D(2026, 12, 17, 7, 0))[:2] == ("2026-12-17-7", 7)
assert svc.slot_of(D(2027, 1, 1, 0, 5))[0] == "2026-12-31-21"
turns = [svc.slot_of(D(2026, 12, d, h))[2] % 2 for d in (16, 17) for h in (7, 11, 17, 21)]
assert turns[:4] != turns[4:] and sum(turns) == 4, "익숙한 것과 색다른 것이 반반"
for t in (0, 1):
    for temp in (3, 30):
        c = ai.candidates("2026-12-17-7", t, temp)
        assert len(set(c)) == 6 and c == ai.candidates("2026-12-17-7", t, temp)
        assert bool(set(c) & set(ai.COMMON[1] + ai.UNUSUAL[1])) == (temp == 30)
assert all(len(m) <= 4 for pool in (ai.COMMON, ai.UNUSUAL) for group in pool for m in group)
ok = lambda menu, text, sky="구름": ai.is_ok({"menu": menu, "text": text}, sky)
assert ok("동태찌개", "손 시린 날엔 동태찌개 앞에 앉아야쥬.")
# 매뉴얼에 적은 예시가 우리 규칙에 걸리면 안 된다
for ex in re.findall(r'^\{"menu".*\}$', ai.load_prompt("weather.md"), re.M):
    ex = json.loads(ex)
    assert ok(ex["menu"], ex["text"]), ex
for menu, text in (("아귀찜", "비 오는 밤이라 아귀찜이 생각나유."), ("주꾸미", "비 내리는 밤엔 매콤한 주꾸미가 생각나네유."),
                   ("불고기", "비 오고 추운 밤이니 불고기 자글자글 구워 느긋하게 드셔 봐유.")):
    assert ok(menu, text, "비"), text
assert ok("파전", "비 오는 날엔 파전이쥬.", "비") and not ok("파전", "비 오는 날엔 파전이쥬.")
assert not ok("국밥", "3도니까 국밥 드세유.") and not ok("국밥", "맛있는 국밥 어때유?")
assert not ok("국밥", "추운데 찌개 어때유?") and not ok("국밥", "추운 날엔 국밥이 좋아요.")

# "유"만 갖다 붙인 끝말
for text in ("뜨끈한 육개장이 속을 데워 주겠유.", "육개장 먹기 좋유.", "육개장 먹기 좋은 날이유.", "육개장이 생각나는 밤이유", "육개장 한 그릇 하유."):
    assert not ok("육개장", text), text
for text in ("육개장이 속을 데워 주겠쥬.", "육개장이 속을 데워 주겠지유.", "육개장이 속을 데워 주겠네유.", "육개장이 속을 데워 줘유.", "육개장 먹기 좋은 날이에유.",
             "추울 땐 육개장이거든유.", "육개장 한 그릇 할래유?", "육개장 한 그릇 어떨까유?", "육개장 드셔유.", "육개장이면 충분해유.", "뜨끈한 육개장 좋은데유."):
    assert ok("육개장", text), text

# 규칙에 걸리면 한 번 더 써 보게 한다
real_ask, tries = ai.ask_json, []
ai.ask_json = lambda name, system, data, *a: tries.append(1) or {"menu": data["메뉴 후보"][0], "text": data["메뉴 후보"][0] + (" 맛집이유." if len(tries) == 1 else " 생각나네유.")}
assert ai.weather_line("2026-12-17-7", 0, "아침", 12, "구름", 5)[0] and len(tries) == 2
ai.ask_json = real_ask

# AI 는 시간대와 날씨마다 한 번만, 실패하면 잠시 쉬었다가
calls = []
real, svc.weather_line = svc.weather_line, lambda *a: calls.append(a) or (None, "AI 답 없음")
assert svc.today(3, 5)["line"] is None and svc.today(2, 6)["why"] == "AI 답 없음" and len(calls) == 1
svc.weather_line = lambda *a: ({"menu": "국밥", "text": a[4]}, "")
assert svc.today(3, 5)["line"] is None, "쉬는 동안은 다시 부르지 않는다"
assert svc.today(61, 5)["line"]["text"] == "비" and svc.today(71, 5)["line"]["text"] == "눈"
svc._now["lines"].clear()
assert svc.today(3, 5)["line"]["text"] == "구름"

print("규칙 통과")

if len(sys.argv) > 1:
    for i, (sky, temp, part, month) in enumerate([("구름", 5, "아침", 12), ("비", 4, "저녁", 12), ("눈", -4, "밤", 1), ("맑음", 12, "점심", 10),
                                                  ("비", 24, "점심", 7), ("맑음", 31, "점심", 8), ("맑음", 19, "저녁", 5), ("구름", 5, "점심", 12),
                                                  ("안개", 9, "아침", 11), ("천둥", 26, "밤", 8)] * 2):
        print(i % 2 and "색다른" or "익숙한", sky, temp, part, "→", real(f"t{i}", i + i // 10, part, month, sky, temp))
