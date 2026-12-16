"""홈 날씨에 달수가 하는 한마디. 하루 4번(7·11·17·21시) 새로 만들고, 같은 날씨면 모두에게 같은 것을 준다.

날씨는 화면이 받아서 보낸다. 배포 서버에서 Open-Meteo 를 부르면 자주 거절당한다 (2026-12-16 확인)."""

import threading
import time
from datetime import datetime, timedelta, timezone

from app.agent.weather import feel_of, weather_line

KST = timezone(timedelta(hours=9))
SLOTS = {7: "아침", 11: "점심", 17: "저녁", 21: "밤"}
RETRY = 600  # AI 가 실패하면 이만큼(초) 뒤에 다시 부른다

_lock = threading.Lock()
_now = {"slot": None, "lines": {}}  # lines: (하늘, 체감) → (문구, 까닭, 다시 부를 때)


def slot_of(now):
    """(시간대 이름표, 시작 시각, 차례). 이름표는 화면의 wxSlot() 과 같은 모양. 7시 전은 어젯밤 것이다."""
    hour = max((h for h in SLOTS if h <= now.hour), default=None)
    day = now.date() if hour else now.date() - timedelta(days=1)
    hour = hour or 21
    # 날마다 하나씩 밀어서 아침엔 늘 익숙한 메뉴만 나오지 않게 한다
    return f"{day.year}-{day.month}-{day.day}-{hour}", hour, list(SLOTS).index(hour) + day.toordinal()


def sky_of(code):
    """화면(HomePage.jsx WTXT)과 같은 이름."""
    if code == 0:
        return "맑음"
    if code <= 3:
        return "구름"
    if code <= 48:
        return "안개"
    if code <= 67 or 80 <= code <= 82:
        return "비"
    return "눈" if code <= 86 else "천둥"


def today(code, temp):
    """{"slot", "line": {"menu", "text"} | None, "why": line 이 없는 까닭}"""
    now = datetime.now(KST)
    slot, hour, turn = slot_of(now)
    sky = sky_of(code)
    # 날씨 종류별로 따로 둔다. 누가 엉뚱한 날씨를 보내도 남의 화면은 그대로고, AI 호출 수도 묶인다
    key = sky, feel_of(temp)
    with _lock:  # 여럿이 한꺼번에 열어도 AI 는 한 번만 부른다
        if _now["slot"] != slot:
            _now.update(slot=slot, lines={})
        line, why, retry_at = _now["lines"].get(key, (None, "", 0))
        if not line and time.monotonic() >= retry_at:
            line, why = weather_line(slot, turn, SLOTS[hour], now.month, sky, temp)
            _now["lines"][key] = line, why, time.monotonic() + RETRY
        return {"slot": slot, "line": line, "why": why}
