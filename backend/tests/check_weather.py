"""날씨 한마디 시험. backend 폴더에서: python -m tests.check_weather
ai 를 붙이면 환경변수 LLM_API_KEY 로 실제 문장도 만들어 본다(돈이 조금 든다)."""

import io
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

# 규칙에 걸리면 한 번 더 써 보게 한다
real_ask, tries = ai.ask_json, []
ai.ask_json = lambda name, system, data, *a: tries.append(1) or {"menu": data["메뉴 후보"][0], "text": data["메뉴 후보"][0] + (" 맛집이유." if len(tries) == 1 else " 생각나네유.")}
assert ai.weather_line("2026-12-17-7", 0, "아침", 12, "구름", 5)[0] and len(tries) == 2
ai.ask_json = real_ask

# AI 는 시간대마다 한 번만, 실패하면 잠시 쉬었다가
calls = []
svc._now.update(slot=None)
svc.urllib.request.urlopen = lambda *a, **k: io.BytesIO(b'{"current":{"weather_code":3,"temperature_2m":5}}')
real, svc.weather_line = svc.weather_line, lambda *a: calls.append(a) or (None, "AI 답 없음")
assert svc.today()["line"] is None and svc.today()["why"] == "AI 답 없음" and svc.today()["wx"] and len(calls) == 1
svc._now["retry_at"] = 0
svc.weather_line = lambda *a: ({"menu": "국밥", "text": "x"}, "")
assert svc.today()["line"] and svc.today()["line"]["menu"] == "국밥"
print("규칙 통과")

if len(sys.argv) > 1:
    for i, (sky, temp, part, month) in enumerate([("구름", 5, "아침", 12), ("비", 4, "저녁", 12), ("눈", -4, "밤", 1), ("맑음", 12, "점심", 10),
                                                  ("비", 24, "점심", 7), ("맑음", 31, "점심", 8), ("맑음", 19, "저녁", 5), ("구름", 5, "점심", 12),
                                                  ("안개", 9, "아침", 11), ("천둥", 26, "밤", 8)] * 2):
        print(i % 2 and "색다른" or "익숙한", sky, temp, part, "→", real(f"t{i}", i + i // 10, part, month, sky, temp))
