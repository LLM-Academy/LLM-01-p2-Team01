"""AI ② 말하기: 찾은 결과 → 달수 말투와 추천 이유. 매뉴얼은 prompts/speak.md."""

import json
import re

from app.agent.client import ask_json, load_prompt, obj
from app.agent.tone import wrong_ending
from app.agent.understand import PENDING, conditions

MAX_MESSAGE = 90
# 매뉴얼에서 쓰지 말라고 한 센 사투리와 어색한 끝말. 나오면 그 문장은 쓰지 않는다
BAD_TONE = r"구먼|디유|는디|겄|슈|군유|나유[,.]|…|\.\.|[요다][.?!,]|[요다]$"
# 가게를 사람처럼 높이거나("연세 있는 집", "노포가 있으시네유") 말이 안 되는 문장. 시험 대화에서 실제로 나온 것들이다
ODD = (r"(연세|나이)\S{0,2}\s*(있|드신|많|지긋|드셨)\S*\s*(집|가게|노포|데|곳|식당)|(노포|집|가게|식당)[가이은는도]?\s*(\S+\s*)?(있으시|계시|계셔|많으시)"
       r"|찾아지|찾아\s*볼\s*만한|여쭤보긴|봐\s*보|\d+곳,\s*\d+곳|(주세|골라\s*보세|줘)유\?|있을\s*것\s*같아")
# 같이 가는 어른. 손님이 말한 사람으로만 부른다 (부모님이라고 했는데 "어머님이랑 가신다니"라고 했다)
FAMILY = (r"어머|엄마", r"아버|아빠", r"할머", r"할아버", r"부모")
# 데이터에 없어서 알 수 없는 평가
UNKNOWN_CLAIM = r"맛있|맛집|조용한|조용히|조용하|넉넉|[시먹]기[는도]? ?(좋|편|괜찮)"
# #뜨끈한국물 태그를 붙인 기준과 같다 (pipeline/make_tags.py 의 SOUP)
SOUP = r"칼국수|국밥|탕(?!수)|찌개|설렁|순대국|해장|국수|수제비|우동|짬뽕|전골|두루치기"

_SCHEMA = obj({
    "message": {"type": "string"},
    "reasons": {"type": "array", "items": obj({"id": {"type": "integer"}, "reason": {"type": "string"}})},
})


def speak(resp, options, context, again, rows, session_id):
    """규칙이 만든 응답(resp)의 말과 추천 이유를 AI 문장으로 바꾼다. AI 를 못 쓰거나 사실과 다르면 그대로 둔다."""
    state = resp["state"]
    data = {"할 일": "question" if resp["type"] == "question" else "again" if again else "result",
            "손님 상황": context, "손님 조건": conditions(state),
            "기본 문장": re.sub(r" 50년 넘은 집도 \d+곳 있고\.", "", resp["message"])}
    if data["손님 조건"].get("같이 가는 사람") == "부모":  # 할머니·가족이랑 간다고 해도 '부모'로 적혀 있다
        data["손님 조건"]["같이 가는 사람"] = "어른"
    if resp["type"] == "question":
        data |= {"물을 것": PENDING[state["pending"]], "보기": [o["label"] for o in options]}
    else:
        by_id = {r["id"]: r for r in rows}
        data["고른 가게"] = [_shop(it, by_id[it["nopo"]["id"]], state) for it in resp["items"]]
        if resp["widened_note"]:
            data["넓힌 조건"] = sorted({it["widened"] for it in resp["items"] if it["widened"]})
            data["손님 조건"] = {k: v for k, v in data["손님 조건"].items() if k in ("출발지", "같이 가는 사람")}
    ai = ask_json("말하기", load_prompt("speak.md"), data, _SCHEMA, session_id)
    if not ai:
        return
    message = _clean_message(ai["message"], data, resp)
    if message and "없어서" not in resp["message"]:  # "그보다 가까운 데는 없어서"는 꼭 전해야 하는 말이다
        resp["message"] = message
    reasons = {r["id"]: r["reason"].strip() for r in ai["reasons"]}
    for item, shop in zip(resp.get("items", []), data.get("고른 가게", [])):
        reason = reasons.get(item["nopo"]["id"], "")
        if reason and len(reason) <= 60 and not re.search(UNKNOWN_CLAIM, reason) and _only_facts(reason, shop) and _years_ok(reason) and _same_rank(reason, item["reason"]):
            item["reason"] = reason


def _clean_message(text, data, resp):
    """AI 가 쓴 말에서 어긋난 문장만 빼고 두 문장까지 남긴다. 쓸 만한 게 없으면 빈 글자."""
    text = re.sub(r"(는구먼|구먼|는군|군)유", "네유", text.strip())  # 가시는구먼유 → 가시네유
    bad = "|".join([BAD_TONE, ODD, UNKNOWN_CLAIM, *(who for who in FAMILY if not re.search(who, data.get("손님 상황") or ""))])
    if resp["type"] == "question":
        facts = data
    else:
        # 가게 이야기(음식, 거리, 가격)는 카드가 한다. 말로 하면 "국밥집 3곳"처럼 틀리기 쉽다
        # 조건을 넓혀 찾았으면 손님 조건의 숫자도 꺼내지 않는다. "말한 대로 찾았다"는 거짓말이 되기 때문이다
        facts = {"수": len(resp["items"])} | ({} if resp["widened_note"] else {"조건": data["손님 조건"]})
        asked = [w for key in ("음식", "뺀 음식", "업종", "가게 모습") for v in conditions(resp["state"]).get(key, [])
                 for w in v.split("·")]
        shops = [w for it in resp["items"] for w in (it["nopo"]["menu"] or "").split("·") if w]
        bad += "|가장|제일|국물|" + "|".join(map(re.escape, asked + shops))
        bad = bad.rstrip("|")
    good = [x.strip() for x in re.findall(r"[^.?!]+[.?!]", text)
            if not re.search(bad, x.strip()) and not wrong_ending(x) and _only_facts(x, facts)][:2]
    message = " ".join(good)
    if len(message) > MAX_MESSAGE or (resp["type"] == "question" and not message.endswith("?")):
        return ""
    return message


def _shop(item, row, state):
    nopo = item["nopo"]
    is_type = row["menu_source"] == "업종"  # 이때 menu_info 는 메뉴가 아니라 가게 종류다
    excluded = [re.escape(w) for menu in state["exclude_menus"] for w in menu.split("·")]
    if "뜨끈한국물" in state["exclude_tags"]:
        excluded.append(SOUP)
    # 손님이 뺀 음식은 AI 에게 알려 주지 않는다. 그래야 추천 이유에 나오지 않는다
    prices = [p for p in ((nopo["good_price"] or {}).get("menu") or "").split(" / ")
              if not (excluded and re.search("|".join(excluded), p))]
    facts = {
        "id": nopo["id"],
        "대표 메뉴": nopo["menu"],
        "가게 종류": row["menu_info"] if is_type and not nopo["menu"] else None,
        "걷는 시간": f"{item['distance_from']['name']}에서 약 {item['walk_min']}분" if item["walk_min"] is not None and item["walk_min"] <= 30 else None,  # 더 멀면 걸어갈 거리가 아니다
        "업력": f"인허가 기준 {nopo['years']}년",
        "착한가격 메뉴": " / ".join(prices),
        "위생": nopo["hygiene"],
        "기본 이유": item["reason"],
    }
    return {k: v for k, v in facts.items() if v}


def _years_ok(reason):
    """업력은 "인허가 기준 ○○년"이라고 했을 때만 믿는다. "모범음식점 지정 40년"은 다른 뜻이 된다."""
    return not re.search(r"\d+년", re.sub(r"인허가 기준 약? ?\d+년", "", reason))


def _same_rank(reason, base):
    """"가장 ○○한"은 규칙이 만든 이유에 있는 말을 그대로 옮겼을 때만 믿는다."""
    if not re.search(r"가장|제일", reason):
        return True
    rank = re.search(r"(남은 )?후보 중 가장 \S+", base)
    return bool(rank) and rank.group(0) in reason and ("남은" in base) == ("남은" in reason)


def _only_facts(text, data):
    """글에 나온 숫자가 모두 받은 정보에 있는가. 가격·거리·연도를 지어낸 문장을 거른다."""
    def numbers(s):
        return set(re.findall(r"\d+", s.replace(",", "")))

    facts = {k: v for k, v in data.items() if k != "id"}
    return bool(text) and numbers(text) <= numbers(json.dumps(facts, ensure_ascii=False))
