"""홈 날씨와 달수의 한마디. 하루 4번(7·11·17·21시)만 새로 만들어 모두에게 같은 것을 준다."""

import json
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

from app.agent.weather import weather_line

KST = timezone(timedelta(hours=9))
SLOTS = {7: "아침", 11: "점심", 17: "저녁", 21: "밤"}
RETRY = 600  # 날씨나 AI 가 실패하면 이만큼(초) 뒤에 다시 부른다
URL = ("https://api.open-meteo.com/v1/forecast?latitude=36.35&longitude=127.38&current=temperature_2m,weather_code"
       "&hourly=precipitation,snowfall&past_hours=6&forecast_hours=1&timezone=Asia%2FSeoul")

_lock = threading.Lock()
_now = {"slot": None, "wx": None, "line": None, "why": "", "retry_at": 0}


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


def today():
    """{"slot", "wx": Open-Meteo 응답 | None, "line": {"menu", "text"} | None, "why": line 이 없는 까닭}"""
    now = datetime.now(KST)
    slot, hour, turn = slot_of(now)
    with _lock:  # 여럿이 한꺼번에 열어도 AI 는 한 번만 부른다
        if _now["slot"] != slot:
            _now.update(slot=slot, wx=None, line=None, why="", retry_at=0)
        if not _now["line"] and time.monotonic() >= _now["retry_at"]:
            try:
                if not _now["wx"]:
                    with urllib.request.urlopen(URL, timeout=3) as res:
                        _now["wx"] = json.load(res)
                cur = _now["wx"]["current"]
                _now["line"], _now["why"] = weather_line(slot, turn, SLOTS[hour], now.month,
                                                          sky_of(cur["weather_code"]), cur["temperature_2m"])
            except Exception as e:  # 날씨가 안 와도 화면은 스스로 불러오거나 계절 문구를 쓴다
                _now["why"] = f"오류: {type(e).__name__}"
            _now["retry_at"] = time.monotonic() + RETRY
        return {k: _now[k] for k in ("slot", "wx", "line", "why")}
