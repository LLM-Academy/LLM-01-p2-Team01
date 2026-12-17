"""날씨 AI: 홈에서 달수가 하는 음식 추천 한마디. 매뉴얼은 prompts/weather.md."""

import logging
import random
import re

from app.agent.client import ask_json, load_prompt, obj
from app.agent.tone import wrong_ending

log = logging.getLogger("uvicorn.error")

# 표준어로 적는다. AI 가 표준어로 고쳐 써도 걸리지 않게 (DB 에는 돈까스·쭈꾸미·아구찜으로 적힌 집이 많다).
# 배포 DB 메뉴판에 파는 노포가 3곳 이상 있는 메뉴만 둔다 (2026-12-16 확인). 홈 메뉴판 그림에 들어가게 4글자까지.
# 익숙한 메뉴와 색다른 메뉴를 시간대마다 번갈아 낸다. 앞이 늘 되는 메뉴, 뒤가 더운 날에만 넣는 찬 메뉴
COMMON = (("칼국수", "국밥", "파전", "수제비", "짬뽕", "설렁탕", "순대국", "두루치기", "김치찌개", "만두", "삼겹살"),
          ("냉면", "콩국수"))
UNUSUAL = (("청국장", "동태찌개", "닭볶음탕", "육개장", "추어탕", "아귀찜", "도가니탕", "낙지볶음", "순두부",
            "간짜장", "울면", "보리밥", "비빔밥", "돈가스", "주꾸미", "불고기"),
           ("막국수", "비빔국수", "물회"))
BAD = r"구먼|디유|는디|겄|슈|군유|[요다][.?]?$|맛있|맛집|\d|\n"  # 센 사투리, 표준어 끝말, 지어낸 평가
HOT = 23  # 이 기온부터 찬 메뉴를 넣는다


def candidates(slot, turn, temp):
    """이번 시간대의 메뉴 후보 6개. 서버가 자다 깨도 같은 시간대엔 같은 후보가 나오게 slot 으로 뽑는다."""
    warm, cold = (COMMON, UNUSUAL)[turn % 2]
    pick = random.Random(slot)
    chosen = pick.sample(cold, 2) if temp >= HOT else []
    return chosen + pick.sample(warm, 6 - len(chosen))


def feel_of(temp):
    return "몹시 추움" if temp <= -3 else "추움" if temp <= 7 else "쌀쌀함" if temp <= 16 else "선선함" if temp < HOT else "더움"


def weather_line(slot, turn, part, month, sky, temp):
    """({"menu", "text"}, ""). 못 만들면 (None, 까닭) 이고 화면이 정해 둔 문구를 쓴다."""
    menus = candidates(slot, turn, temp)
    schema = obj({"menu": {"type": "string", "enum": menus}, "text": {"type": "string"}})
    data = {"날씨": f"{sky}, {feel_of(temp)}", "때": part, "달": f"{month}월", "메뉴 후보": menus}
    for _ in range(2):  # 규칙에 걸리면 한 번만 더 써 보게 한다
        ai = ask_json("날씨", load_prompt("weather.md"), data, schema, "weather")
        if not ai:
            return None, "AI 답 없음"
        # 문장 끝의 물결·느낌표는 마침표로 바꿔 쓴다
        line = {"menu": ai["menu"], "text": re.sub(r"[~!]+$", ".", ai["text"].strip())}
        if line["menu"] in menus and is_ok(line, sky):
            return line, ""
        data["걸린 문장"] = line["text"]
        log.warning("AI 날씨: 규칙에 걸려 쓰지 않음: %s", line)  # 손님 말이 들어 있지 않아 남겨도 된다
    return None, f"규칙에 걸림: {line['text']}"


def is_ok(line, sky):
    text = line["text"]
    bad = BAD
    if sky not in ("비", "천둥"):  # 천둥은 비와 함께 온다
        bad += r"|비가|비 ?오|비 ?내|빗|장마|우산"
    if sky != "눈":
        bad += r"|눈이|눈 ?오|눈 ?내|눈발|함박눈"
    return (line["menu"] in text and len(text) <= 40 and bool(re.search(r"[유쥬][.?]?$", text))
            and not re.search(bad, text) and not wrong_ending(text))
