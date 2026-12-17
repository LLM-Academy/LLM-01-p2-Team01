"""AI ① 알아듣기: 손님 말 → 조건. 매뉴얼은 prompts/understand.md."""

from app.agent.client import ask_json, load_prompt, obj
from app.services.nopo import LANDMARKS

PLACES = {"대전역": "daejeon_station", "성심당": "sungsimdang", "볼파크": "ballpark"}
DISTRICTS = ["중구", "동구", "서구", "유성구", "대덕구"]
# AI 에게 보여 주는 말 → DB 의 음식 분류. "중식"은 AI 가 자주 헷갈려서 쉬운 말로 바꿔 보여 준다
CATEGORIES = {"밥과 국": "밥·국", "고깃집": "고기", "면집": "면", "해산물집": "해산물",
              "중국집": "중식", "술집": "주점", "분식집": "분식", "빵집": "제과"}
TAGS = ["해장", "뜨끈한국물", "시원한", "술한잔", "이북식"]
MOODS = ["골목안", "시장통", "작은가게", "넓은가게", "2층숨은집", "지하노포", "문화유산옆", "대전명물", "백년가게"]
WITH = ["혼자", "부모", "친구", "연인", "아이", "여럿"]
PRIORITIES = ["distance", "price", "hygiene", "years", "menu", "mood"]
KINDS = ["search", "here", "ask_info", "outside", "off_topic"]
PENDING = {"area": "동네", "when": "언제", "food": "음식", "walk": "걷는 시간", "with": "같이 가는 사람",
           "mood": "분위기", "years": "오래된 정도"}


def _one(values):
    return {"type": "string", "enum": ["", *values]}


def _many(values):
    return {"type": "array", "items": {"type": "string", "enum": list(values)}}


def _schema(menus, dongs):
    """고를 수 있는 값을 DB 에 실제로 있는 것으로 묶어, 없는 음식·동네를 지어내지 못하게 한다."""
    return obj({
        "kind": {"type": "string", "enum": KINDS},
        "place": _one(PLACES), "spot": {"type": "string"}, "departs": {"type": "boolean"},
        "district": _one(DISTRICTS), "dong": _one(dongs),
        "menus": _many(menus), "ex_menus": _many(menus),
        "tags": _many(TAGS), "ex_tags": _many(TAGS),
        "categories": _many(CATEGORIES), "ex_categories": _many(CATEGORIES),
        "moods": _many(MOODS), "ex_moods": _many(MOODS),
        "with": _one(WITH), "min_years": {"type": "integer"}, "walk_min": {"type": "integer"},
        "priority": _one(PRIORITIES), "no_matter": _many(PENDING.values()),
        "far": {"type": "boolean"}, "another": {"type": "boolean"},
        "ordinal": {"type": "integer", "enum": [0, 1, 2, 3]},
        "context": {"type": "string"},
    })


def understand(message, state, rows, session_id):
    """services/chat.py 의 parse() 와 같은 모양으로 돌려준다. AI 를 못 쓰면 None."""
    dong_district = {r["dong"]: r["district"] for r in rows if r["dong"]}
    menus = sorted({r["menu_keyword"] for r in rows if r["menu_keyword"]})
    ai = ask_json(
        "알아듣기", load_prompt("understand.md"),
        {
            "지금까지 조건": conditions(state),
            "방금 물은 것": PENDING.get(state["pending"], ""),
            "추천한 집 수": len(state["last_ids"]),
            "손님 말": message[:500],
        },
        _schema(menus, sorted(dong_district)), session_id,
    )
    if not ai:
        return None
    if ai["place"] and ai["dong"]:
        # "성심당 들렀다가 둔산동에서" 처럼 걸어갈 수 없는 곳이면 먹을 동네만 남긴다
        column = LANDMARKS[PLACES[ai["place"]]]["column"]
        walks = [r[column] for r in rows if r["dong"] == ai["dong"] and r[column] is not None]
        if not walks or min(walks) > 30:
            ai["place"] = ""
    return to_parsed(ai, dong_district)


def to_parsed(ai, dong_district):
    """AI 답 → 규칙이 쓰는 조건."""
    if ai["kind"] != "search":
        # 먹을 곳 찾기가 아니면 조건으로 쓰지 않는다
        ai = {**ai, **{k: [] for k, v in ai.items() if isinstance(v, list)},
              "place": "", "spot": "", "district": "", "dong": "", "with": "", "priority": "",
              "min_years": 0, "walk_min": 0, "far": False, "another": False}
    priority = ai["priority"] or ("distance" if ai["far"] else "")
    parsed = {k: ai[k] for k in ("menus", "ex_menus", "tags", "ex_tags", "moods", "ex_moods",
                                 "far", "another", "context")}
    topics = {label: kind for kind, label in PENDING.items()}
    return parsed | {
        "by_ai": True, "no_matter": [topics[t] for t in ai["no_matter"]],
        "categories": [CATEGORIES[c] for c in ai["categories"]],
        "ex_categories": [CATEGORIES[c] for c in ai["ex_categories"]],
        "place": PLACES.get(ai["place"]), "place_said": ai["departs"], "spot": (ai.get("spot") or "").strip()[:40] or None,
        "districts": [ai["district"]] if ai["district"] else [],
        "dongs": [(ai["dong"], dong_district[ai["dong"]])] if ai["dong"] else [],
        "with": ai["with"] or None,
        "quiet": False,  # AI 는 조용한 데를 ex_categories 로 바꿔 적는다
        "prefs": [priority] if priority and priority != "mood" else [],
        "priority": priority or None,
        "min_years": ai["min_years"] if ai["min_years"] > 0 else None,
        "walk_min": ai["walk_min"] if ai["walk_min"] > 0 else None,
        "ordinal": ai["ordinal"] - 1 if ai["ordinal"] else None,
        "outside": ai["kind"] == "outside", "here": ai["kind"] == "here",
        "unknown_data": ai["kind"] == "ask_info", "offtopic": ai["kind"] == "off_topic",
    }


def conditions(state):
    """state 에서 AI 에게 알려 줄 조건만 우리말로 추린다."""
    area = state["area"]
    found = {
        "출발지": (state["from"] or {}).get("name"),
        "동네": area.get("near") or area.get("alias") or area.get("dong") or area.get("district"),
        "음식": state["menus"] + state["tags"], "뺀 음식": state["exclude_menus"] + state["exclude_tags"],
        "업종": state["categories"], "뺀 업종": state["exclude_categories"],
        "가게 모습": state["moods"], "같이 가는 사람": state["with"],
        "업력": f"{state['min_years']}년 이상" if state["min_years"] else None,
        "걷는 시간": f"{state['max_walk_min']}분 안" if state["max_walk_min"] else None,
    }
    return {k: v for k, v in found.items() if v}
