"""추천 챗봇의 규칙 부분 (docs/api.md "추천 챗봇", 통합 기획서 4-1 · 5-1 · 5-2 ④ · 5-4).

규칙이 하는 일: 후보 검색, 보기 만들기, 기준별 3곳 고르기, 거리 계산.
AI가 하는 일(AI ① 알아듣기, AI ② 말하기)은 backend/app/agent/ 에 있다.
AI를 쓸 수 없을 때(키 없음, 한도 초과, 오류)는 규칙이 대신한다.
  - AI ① 대신: 아래 parse() 가 낱말을 보고 조건을 찾는다 (정해 둔 낱말만 알아듣는다).
  - AI ② 대신: 정해 둔 문장 틀로 말하고, 추천 이유는 DB 사실로만 짧게 쓴다.
서버는 대화를 저장하지 않는다. 필요한 것은 모두 state 에 담아 화면이 다시 보내 준다.
"""

import json
import re
import time
import urllib.request
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone

from app.agent.speak import speak
from app.agent.understand import understand
from app.services.me import for_chat
from app.services.nopo import LANDMARKS, WALK_M_PER_MIN, all_confirmed, to_public

# 이번 요청의 내 취향·인기 점수 (handle 에서 한 번 읽음). state 에 넣지 않는 건 화면으로 돌려보내지 않으려고
_WX = ContextVar("wx", default=None)  # 그날 날씨 종류: warm / cool / None
_ME = ContextVar("me", default={"pop": {}, "tags": {}, "priority": ["distance", "price", "likes"], "areas": [], "disliked": set()})

MAX_QUESTIONS = 5      # 첫 질문 포함 최대 질문 수 (기획서 4-3의 4개 + 12/14 "언제 가셔유?")
DEFAULT_RADIUS = 30    # 출발지를 말하면 걸어서 30분 안에서 찾는다 (30분 넘으면 "도보 이동 어려움")
NEAR_RADIUS = 15       # "○○ 근처" 보기를 고르면 걸어서 15분 안
REFUSE = "제가 답변할 수 없는 질문입니다"

FIRST_EXAMPLES = [
    "대전역에서 출발, 해장할 국밥",
    "성심당 들렀다가 걸어갈 수 있는 국숫집",
    "6시 반 경기 전에 볼파크 근처 노포",
    "엄마랑 조용한 데서 저녁",
]
AFTER_EXAMPLES = ["첫 번째 좀 멀다", "국물 말고 다른 거", "다른 데 보여 줘"]

CRITERIA = {
    "distance": "걷기 귀찮다면",
    "price": "가성비가 중요하면",
    "hygiene": "깔끔쟁이라면",
    "years": "오래된 맛이 궁금하면",
    "menu": "이 메뉴가 땡기면",
}
PRIORITY_OPTIONS = [
    ("by:distance", "거리"), ("by:price", "가격"), ("by:hygiene", "위생"),
    ("by:menu", "메뉴"), ("by:years", "업력"), ("by:mood", "분위기"),
]
# "뭐가 제일 중요해유?"에 말로 답할 때 알아듣는 낱말
PRIORITY_WORDS = [
    (r"거리|가까|멀", "distance"), (r"가격|싼|싸게|저렴|가성비", "price"),
    (r"위생|깨끗|청결|깔끔", "hygiene"), (r"메뉴|맛", "menu"),
    (r"업력|오래|역사", "years"), (r"분위기|감성|노포스러|노포 느낌", "mood"),
]
# 분위기 순: 노포다운 장소 태그가 많은 집부터 (시연 프로토타입과 같은 태그)
MOOD_RANK_TAGS = ["골목안", "시장통", "문화유산옆", "2층숨은집", "지하노포", "백년가게"]
RANK_LABELS = {
    "distance": "가까운 순", "price": "착한가격업소 중 가까운 순", "hygiene": "위생 인증 집 중 가까운 순",
    "menu": "메뉴가 맞는 집 중 가까운 순", "years": "오래된 순", "mood": "노포 분위기 순",
}

# ── 낱말 사전 (AI ① 을 쓸 수 없을 때의 규칙) ─────────────────────────

DISTRICTS = ["중구", "동구", "서구", "유성구", "대덕구"]
PLACE_WORDS = [
    (r"대전역", "daejeon_station"),
    (r"성심당", "sungsimdang"),
    (r"볼파크|야구장|야구|경기\s*(전|보|보러|끝)|한화", "ballpark"),
]
OUTSIDE_WORDS = r"세종|청주|천안|공주|논산|계룡|옥천|서울|부산|대구|광주|인천|울산|수원|전주|제주|강릉|여수|경주"
CATEGORY_WORDS = [
    (r"고기|고깃집|구이", "고기"),
    (r"중식|중국집|중화요리", "중식"),
    (r"해산물|생선|횟집", "해산물"),
    (r"분식|떡볶이|김밥", "분식"),
    (r"빵|제과|베이커리|디저트", "제과"),
    (r"(?<![가-힣])술|한잔|한 잔|소주|맥주|주점", "주점"),
    (r"면\s*요리|면\s*종류|면류", "면"),
]
FOOD_TAG_WORDS = [
    (r"해장", "해장"),
    (r"국물|뜨끈|뜨거운|따뜻|따끈|따순", "뜨끈한국물"),
    (r"시원한|시원하", "시원한"),
]
MOOD_TAG_WORDS = [
    (r"골목", "골목안"),
    (r"시장", "시장통"),
    (r"넓은|단체|회식|모임", "넓은가게"),
    (r"작은|아담", "작은가게"),
    (r"명물|유명한", "대전명물"),
    (r"백년가게", "백년가게"),
]
MOOD_TAGS = ["골목안", "시장통", "넓은가게", "작은가게", "문화유산옆", "대전명물", "2층숨은집", "지하노포", "백년가게"]
YEARS_OPTIONS = [(50, "50년 넘은 집"), (40, "40년 넘은 집")]
WITH_WORDS = [
    (r"엄마|아빠|부모|어머니|아버지|어머님|아버님|어르신|할머니|할아버지|가족", "부모"),
    (r"혼자|혼밥|혼술", "혼자"),
    (r"친구|동료|회사 사람", "친구"),
    (r"애인|데이트|여자친구|남자친구|여친|남친", "연인"),
    (r"아이|애들|아기|딸|아들", "아이"),
    (r"여럿|단체|회식|모임|다같이|다 같이", "여럿"),
]
# 누구랑 가는지 묻는 보기 (시연 프로토타입과 같은 4가지)
WITH_OPTIONS = [("혼자", "혼자"), ("친구", "친구·연인"), ("부모", "가족·어른이랑"), ("여럿", "여럿이")]
WALK_OPTIONS = [(10, "10분 안"), (20, "20분 안")]
NEGATION = r"\s*(말고|빼고|말구|싫|제외|별로|아니|안\s*땡)"
PREF_WORDS = [
    (r"싸|저렴|가성비|가격", "price"),
    (r"깨끗|깔끔|위생", "hygiene"),
    (r"가까운|가깝|안\s*멀", "distance"),
    (r"오래된|전통|역사|노포다운", "years"),
]
UNKNOWN_DATA = r"주차|예약|웨이팅|대기|콜키지|반려|애견|와이파이|화장실|카드\s*되"
OFFTOPIC = r"주식|코인|코딩|프로그래밍|번역|숙제|과제|뉴스|노래|영화|게임|정치|선거|연애 상담|날씨 알려"
ORDINALS = [(r"첫\s*(번|째)|1\s*번|하나", 0), (r"두\s*(번|째)|2\s*번", 1), (r"세\s*(번|째)|3\s*번|마지막", 2)]


def _menu_words(rows):
    """DB의 대표 메뉴(menu_keyword)를 낱말로 쪼갠다. 예: '짜장·짬뽕' → 짜장, 짬뽕."""
    words = {}
    for r in rows:
        menu = r["menu_keyword"]
        if not menu:
            continue
        for part in menu.split("·"):
            part = part.strip()
            if len(part) >= 2:
                words.setdefault(part, set()).add(menu)
    # 한 글자 메뉴는 다른 말에 섞이기 쉬워 앞뒤가 한글이 아닐 때만 알아듣는다
    words.setdefault("회", set()).add("회")
    return words


def _dongs(rows):
    return sorted({r["dong"] for r in rows if r["dong"]}, key=len, reverse=True)


def _has(pattern, text):
    return re.search(pattern, text) is not None


def _negated(text, start, end):
    return re.match(NEGATION, text[end:end + 8]) is not None


def parse(text, rows):
    """말 → 조건. AI ① (agent/understand.py)을 쓸 수 없을 때 대신 쓴다."""
    found = {
        "place": None, "place_said": False, "districts": [], "dongs": [],
        "menus": [], "categories": [], "tags": [], "moods": [],
        "ex_menus": [], "ex_categories": [], "ex_tags": [], "ex_moods": [],
        "with": None, "quiet": False, "prefs": [], "min_years": None, "walk_min": None,
        "far": False, "another": False, "ordinal": None,
        "outside": False, "here": False, "unknown_data": False, "offtopic": False,
    }
    if not text:
        return found

    for pattern, key in PLACE_WORDS:
        m = re.search(pattern, text)
        if m:
            found["place"] = key
            found["place_said"] = _has(r"에서|출발|도착|내려|인데|있어|있는데", text[m.end():m.end() + 6])
            break
    for d in DISTRICTS:
        if re.search(rf"(?<![가-힣]){d}", text):
            found["districts"].append(d)
    dong_district = {r["dong"]: r["district"] for r in rows if r["dong"]}
    for dong in _dongs(rows):
        # 두 글자 동(법동, 내동 …)은 다른 말에 섞이기 쉬워 뒤에 조사가 오거나 끝날 때만 알아듣는다
        after = "" if len(dong) >= 3 else r"(?=$|[^가-힣]|에|쪽|근처|으로|로|인데|이)"
        if re.search(rf"(?<![가-힣]){dong}{after}", text) and dong not in DISTRICTS:
            found["dongs"].append((dong, dong_district[dong]))
    found["outside"] = _has(OUTSIDE_WORDS, text)

    def collect(pairs, plus, minus):
        for pattern, value in pairs:
            for m in re.finditer(pattern, text):
                target = minus if _negated(text, m.start(), m.end()) else plus
                if value not in found[target]:
                    found[target].append(value)

    for word, menus in _menu_words(rows).items():
        pattern = rf"(?<![가-힣]){word}(?=$|[^가-힣]|[가를랑이도는나요])" if len(word) == 1 else re.escape(word)
        for m in re.finditer(pattern, text):
            target = "ex_menus" if _negated(text, m.start(), m.end()) else "menus"
            for menu in menus:
                if menu not in found[target]:
                    found[target].append(menu)
    collect(CATEGORY_WORDS, "categories", "ex_categories")
    collect(FOOD_TAG_WORDS, "tags", "ex_tags")
    collect(MOOD_TAG_WORDS, "moods", "ex_moods")

    for pattern, who in WITH_WORDS:
        if _has(pattern, text):
            found["with"] = who
            break
    m = re.search(r"(\d{2})\s*년\s*(넘|이상|된|짜리|째)", text)
    found["min_years"] = int(m.group(1)) if m else None
    m = re.search(r"(\d{1,2})\s*분\s*(안|이내|거리|정도|까지|내)?", text)
    if m and not re.search(r"시\s*\d{1,2}\s*분", text):  # "6시 30분"은 걷는 시간이 아니다
        found["walk_min"] = int(m.group(1))
    elif _has(r"많이\s*(못|안)\s*걷|걷기\s*싫|조금만\s*걷", text):
        found["walk_min"] = 10
    found["quiet"] = _has(r"조용|시끄러", text)
    for pattern, key in PREF_WORDS:
        if _has(pattern, text):
            found["prefs"].append(key)

    found["far"] = _has(r"멀|먼\s*데|가까운\s*데로|더\s*가까", text) and not _has(r"안\s*멀", text)
    found["another"] = _has(r"다른\s*(데|곳|집|거)|딴\s*(데|곳|집)|또\s*(보여|추천)|더\s*보여", text)
    for pattern, idx in ORDINALS:
        if _has(pattern, text):
            found["ordinal"] = idx
            break
    found["here"] = _has(r"여기서|여기\s*근처|내\s*근처|근처에|가까운\s*데", text)
    found["when"] = parse_when(text)
    found["unknown_data"] = _has(UNKNOWN_DATA, text)
    found["offtopic"] = _has(OFFTOPIC, text)
    return found


def _understood(p):
    """조건으로 쓸 만한 걸 하나라도 알아들었나."""
    keys = ["place", "districts", "dongs", "menus", "categories", "tags", "moods",
            "ex_menus", "ex_categories", "ex_tags", "ex_moods", "with", "quiet", "prefs", "min_years", "walk_min", "when"]
    return any(p.get(k) for k in keys)


# ── state ───────────────────────────────────────────────────────────────────

def new_state():
    return {
        "from": None, "area": {"district": None, "dong": None},
        "menus": [], "categories": [], "exclude_categories": [], "exclude_menus": [],
        "tags": [], "exclude_tags": [], "moods": [], "exclude_moods": [],
        "with": None, "min_years": None, "max_walk_min": None,
        "prefs": [], "asked": [], "question_count": 0, "pending": None,
        "phase": "asking", "shown_ids": [], "rejected_ids": [], "last_ids": [],
        "priority": None, "priority_offset": 0,
        "when": None, "when_said": False,
    }


def _load_state(raw):
    state = new_state()
    if isinstance(raw, dict):
        for key in state:
            if key in raw and raw[key] is not None:
                state[key] = raw[key]
    return state


def _add(lst, values):
    for v in values:
        if v not in lst:
            lst.append(v)


def _remove(lst, values):
    for v in values:
        if v in lst:
            lst.remove(v)


def _set_with(state, who):
    """누구랑 가는지. 데이터에 '조용함'·'가게 크기'가 따로 없어 태그와 업종으로 대신한다 (기획서 5-2 ③)."""
    state["with"] = who
    if who == "부모":
        # 어른과 가면 조용한 곳: 시끄럽기 쉬운 주점·고깃집을 뺀다
        _add(state["exclude_categories"], ["주점", "고기"])
        _remove(state["categories"], ["주점", "고기"])
    elif who == "여럿":
        _add(state["exclude_moods"], ["작은가게"])


def apply_parsed(state, p):
    """알아들은 조건을 state 에 더한다. 앞에서 말한 조건은 그대로 둔다."""
    changed = False
    if p["place"]:
        state["from"] = {"key": p["place"], "name": LANDMARKS[p["place"]]["name"], "said": p["place_said"]}
        changed = True
    if p["dongs"]:
        dong, district = p["dongs"][0]
        state["area"] = {"district": district, "dong": dong}
        changed = True
    elif p["districts"]:
        state["area"] = {"district": p["districts"][0], "dong": None}
        changed = True
    for plus, minus, s_plus, s_minus in (
        ("menus", "ex_menus", "menus", "exclude_menus"),
        ("categories", "ex_categories", "categories", "exclude_categories"),
        ("tags", "ex_tags", "tags", "exclude_tags"),
        ("moods", "ex_moods", "moods", "exclude_moods"),
    ):
        if p[plus] or p[minus]:
            changed = True
        _add(state[s_plus], p[plus])
        _remove(state[s_plus], p[minus])
        _add(state[s_minus], p[minus])
    if p["with"]:
        _set_with(state, p["with"])
        changed = True
    if p["walk_min"]:
        state["max_walk_min"] = p["walk_min"]
        changed = True
    if p["min_years"]:
        state["min_years"] = p["min_years"]
        changed = True
    if p["quiet"]:
        # 조용한지는 데이터에 없다. 시끄럽기 쉬운 업종(주점·고깃집)을 빼는 방식으로 고른다 (기획서 5-2 ③)
        _add(state["exclude_categories"], ["주점", "고기"])
        _remove(state["categories"], ["주점", "고기"])
        changed = True
    if p.get("when"):
        state["when"] = p["when"]
        state["when_said"] = False
        changed = True
    if p["prefs"]:
        state["prefs"] = p["prefs"] + [x for x in state["prefs"] if x not in p["prefs"]]
        changed = True
    return changed


# ── 후보 찾기 ────────────────────────────────────────────────────────────────

def _walk(state, row):
    """(걷는 분, 기준 이름, 종류). 출발지를 말했으면 그곳, 아니면 가장 가까운 기준 장소에서 잰다.
    기획서는 '동네마다 정한 랜드마크'에서 재도록 했지만 그 좌표가 아직 없어(api.md 미정),
    지금은 DB에 걷는 시간이 있는 대전역·성심당·볼파크 중 가까운 곳을 쓴다."""
    frm = state["from"]
    if frm:
        minutes = row[LANDMARKS[frm["key"]]["column"]]
        return minutes, frm["name"], "said" if frm.get("said") else "landmark"
    best = min(LANDMARKS.items(), key=lambda kv: row[kv[1]["column"]] if row[kv[1]["column"]] is not None else 9999)
    return row[best[1]["column"]], best[1]["name"], "landmark"


def _food_ok(state, row):
    menus, cats, tags = state["menus"], state["categories"], state["tags"]
    if not (menus or cats or tags):
        return True
    return (row["menu_keyword"] in menus) or (row["category"] in cats) or any(t in row["tag_names"] for t in tags)


def _excluded(state, row):
    return (row["category"] in state["exclude_categories"]
            or row["menu_keyword"] in state["exclude_menus"]
            or any(t in row["tag_names"] for t in state["exclude_tags"])
            or any(t in row["tag_names"] for t in state["exclude_moods"]))


def _area_ok(state, row, relax=()):
    """지역 조건. 'distance' 로 넓히면 동 → 같은 구, 걷는 시간 → 30분. 'region' 이면 대전 전체."""
    if "region" in relax:
        return True
    area = state["area"]
    if area.get("dong") and "distance" not in relax and row["dong"] != area["dong"]:
        return False
    if area.get("district") and row["district"] != area["district"]:
        return False
    if state["from"]:
        limit = DEFAULT_RADIUS if "distance" in relax else (state["max_walk_min"] or DEFAULT_RADIUS)
        minutes = _walk(state, row)[0]
        if minutes is None or minutes > limit:
            return False
    return True


def candidates(state, rows, relax=()):
    """state 조건에 맞는 노포. relax 에 넣은 조건은 넓힌다 ('mood', 'distance', 'food', 'region')."""
    out = []
    for r in rows:
        if _excluded(state, r):
            continue
        if "food" not in relax and not _food_ok(state, r):
            continue
        if "mood" not in relax and state["moods"] and not any(t in r["tag_names"] for t in state["moods"]):
            continue
        if state["min_years"] and date.today().year - r["license_date"].year < state["min_years"]:
            continue
        if not _area_ok(state, r, relax):
            continue
        if state["when"] and _closed_at(r, state["when"]):
            continue
        out.append(r)
    return out


def _food_group(row):
    return ("food", row["menu_keyword"]) if row["menu_keyword"] else ("cat", row["category"])


# ── 질문 ────────────────────────────────────────────────────────────────────

def _summary(state, cands):
    """'대전역 근처에 노포가 14곳 있어유. 50년 넘은 집도 둘 있고.'"""
    if state["from"]:
        where = f"{state['from']['name']} 근처에"
    elif state["area"].get("dong") or state["area"].get("district"):
        where = f"{state['area'].get('dong') or state['area'].get('district')}에"
    else:
        where = "대전에"
    old = sum(1 for r in cands if date.today().year - r["license_date"].year >= 50)
    text = f"{where} 노포가 {len(cands)}곳 있어유."
    if old:
        text += f" 50년 넘은 집도 {old}곳 있고."
    return text


def _options_area(state, cands):
    opts = []
    for key, lm in LANDMARKS.items():
        n = sum(1 for r in cands if r[lm["column"]] is not None and r[lm["column"]] <= NEAR_RADIUS)
        if n:
            label = {"daejeon_station": "대전역 근처", "sungsimdang": "성심당 근처", "ballpark": "야구장 가는 길"}[key]
            opts.append({"id": f"near:{key}", "label": label, "count": n})
    if not opts:
        by_d = {}
        for r in cands:
            by_d[r["district"]] = by_d.get(r["district"], 0) + 1
        opts = [{"id": f"district:{d}", "label": d, "count": n}
                for d, n in sorted(by_d.items(), key=lambda kv: -kv[1])[:3]]
    return opts[:3]


def _options_food(state, cands):
    counts = {}
    for r in cands:
        g = _food_group(r)
        counts[g] = counts.get(g, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
    return [{"id": f"{kind}:{value}", "label": value, "count": n} for (kind, value), n in top]


def _options_tags(cands, tag_names):
    counts = {}
    for r in cands:
        for t in r["tag_names"]:
            if t in tag_names:
                counts[t] = counts.get(t, 0) + 1
    top = sorted(counts.items(), key=lambda kv: -kv[1])[:3]
    return [{"id": f"tag:{t}", "label": t, "count": n} for t, n in top if n < len(cands)]


def _options_years(cands):
    this_year = date.today().year
    opts = []
    for min_years, label in YEARS_OPTIONS:
        n = sum(1 for r in cands if this_year - r["license_date"].year >= min_years)
        if 0 < n < len(cands):
            opts.append({"id": f"years:{min_years}", "label": label, "count": n})
    return opts


# ── 언제 가는지 · 그날 날씨 (12/14) ─────────────────────────────────────────────

KST = timezone(timedelta(hours=9))  # 서머타임 없음. 배포 이미지에 tzdata 가 없어도 되게
DAYS = "월화수목금토일"  # date.weekday() 순서
WHEN_WORDS = {480: "아침", 720: "점심", 1110: "저녁", 1260: "밤"}


def _today():
    return datetime.now(KST).date()


def _when(d, minute=None, word=None):
    label = "오늘" if d == _today() else f"{d.month}/{d.day}({DAYS[d.weekday()]})"
    if minute is not None:
        label += " " + (word or f"{minute // 60}:{minute % 60:02d}")
    return {"date": d.isoformat(), "min": minute, "label": label}


def _now_when():
    n = datetime.now(KST)
    return {"date": n.date().isoformat(), "min": n.hour * 60 + n.minute, "label": "지금"}


def parse_when(text):
    """'토요일 점심', '내일 저녁', '12월 25일', '이번 주말' → {"date", "min", "label"}. 없으면 None."""
    if _has(r"지금\s*(바로|당장|갈)|당장", text):
        return _now_when()
    today, off = _today(), None
    md = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text)
    wd = re.search(r"([월화수목금토일])요일", text)
    if md:
        try:
            d = date(today.year, int(md.group(1)), int(md.group(2)))
        except ValueError:
            d = None
        if d:
            if d < today:
                d = d.replace(year=today.year + 1)
            off = (d - today).days
    elif dm := re.search(r"(?<!\d)(\d{1,2})\s*일(?!\s*(뒤|후|간|동안|째))", text):
        # "16일": 이번 달, 이미 지났으면 다음 달
        day = int(dm.group(1))
        y, m = (today.year, today.month) if day >= today.day else \
            ((today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1))
        try:
            off = (date(y, m, day) - today).days
        except ValueError:
            off = None
    elif _has(r"모레", text):
        off = 2
    elif _has(r"내일", text):
        off = 1
    elif _has(r"오늘", text):
        off = 0
    elif wd:
        off = (DAYS.index(wd.group(1)) - today.weekday()) % 7 + (7 if _has(r"다음\s*주", text) else 0)
    elif _has(r"주말", text):
        off = (5 - today.weekday()) % 7 + (7 if _has(r"다음\s*주", text) else 0)
    minute, word = None, None
    tm = None if _has(r"경기|야구|직관", text) else re.search(r"(오전|오후)?\s*(\d{1,2})\s*시(?!간)\s*(반)?", text)
    if tm:
        h = int(tm.group(2))
        if tm.group(1) == "오후" or (not tm.group(1) and h <= 9):
            h += 12
        minute = min(h, 23) * 60 + (30 if tm.group(3) else 0)
    else:
        for pattern, m in ((r"아침", 480), (r"점심|낮에", 720), (r"저녁", 1110), (r"야식|밤에|늦게", 1260)):
            if _has(pattern, text):
                minute, word = m, WHEN_WORDS[m]
                break
    if off is None and minute is None:
        return None
    return _when(today + timedelta(days=off or 0), minute, word)


def _hhmm(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _closed_at(row, when):
    """그날·그 시간에 문을 닫았나. 정보가 없거나 '첫째·셋째'처럼 주마다 다른 휴무는 열었다고 본다."""
    d = date.fromisoformat(when["date"])
    off = row["closed_days"] or ""
    if not re.search(r"연중무휴|매일|첫째|둘째|셋째|넷째|다섯째", off):
        days = re.findall(r"([월화수목금토일])요일", off)
        span = re.search(r"([월화수목금토일])요일\s*~\s*([월화수목금토일])요일", off)
        if span:
            a, b = DAYS.index(span.group(1)), DAYS.index(span.group(2))
            days = [DAYS[(a + i) % 7] for i in range((b - a) % 7 + 1)]
        if DAYS[d.weekday()] in days:
            return True
    hours = re.search(r"(\d{1,2}:\d{2})\s*~\s*(\d{1,2}:\d{2})", row["open_hours"] or "")
    if when["min"] is None or not hours:
        return False
    o, c, m = _hhmm(hours.group(1)), _hhmm(hours.group(2)), when["min"]
    brk = re.search(r"(?:준비\s*시간|브레이크|Break\s*Time)\s*(\d{1,2}:\d{2})\s*~\s*(\d{1,2}:\d{2})", row["open_hours"], re.I)
    if brk and _hhmm(brk.group(1)) <= m < _hhmm(brk.group(2)):
        return True
    return not (o <= m < c) if c > o else not (m >= o or m < c)


def _options_when(state, cands):
    n = datetime.now(KST)
    today, tomorrow = n.date(), n.date() + timedelta(days=1)
    sat = today + timedelta(days=(5 - today.weekday()) % 7)
    choices = [("now", "지금 바로", _now_when())]
    if n.hour < 17:
        choices.append((f"{today}@1110", "오늘 저녁", _when(today, 1110, "저녁")))
    choices += [(f"{tomorrow}@720", "내일 점심", _when(tomorrow, 720, "점심")),
                (f"{tomorrow}@1110", "내일 저녁", _when(tomorrow, 1110, "저녁")),
                (f"{sat}@720", "이번 주말 점심", _when(sat, 720, "점심"))]
    opts = []
    for value, label, when in choices:
        cnt = sum(1 for r in cands if not _closed_at(r, when))
        if cnt:
            opts.append({"id": f"when:{value}", "label": label, "count": cnt})
    return opts


_FORECAST = {"day": None, "data": {}}


def _forecast():
    """대전 16일 예보 (Open-Meteo, 키 없음). 하루 한 번만 불러온다. 실패하면 빈 값(계절로 대신)."""
    today = _today().isoformat()
    if _FORECAST["day"] != today:
        try:
            url = ("https://api.open-meteo.com/v1/forecast?latitude=36.35&longitude=127.38"
                   "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                   "&forecast_days=16&timezone=Asia%2FSeoul")
            with urllib.request.urlopen(url, timeout=3) as res:
                d = json.load(res)["daily"]
            _FORECAST["data"] = {t: {"code": d["weather_code"][i], "hi": round(d["temperature_2m_max"][i]),
                                     "lo": round(d["temperature_2m_min"][i]),
                                     "pop": d["precipitation_probability_max"][i] or 0}
                                 for i, t in enumerate(d["time"])}
            _FORECAST["day"] = today
        except Exception:
            _FORECAST["data"] = {}  # 다음 요청 때 다시 시도
    return _FORECAST["data"]


def weather_for(when):
    """{"kind": "warm"(뜨끈한 게 좋은 날) | "cool"(시원한 게 좋은 날) | None, "text": 손님에게 할 말}."""
    d = date.fromisoformat(when["date"])
    f = _forecast().get(when["date"])
    if not f:
        season = "겨울" if d.month in (12, 1, 2) else "봄" if d.month <= 5 else "여름" if d.month <= 8 else "가을"
        kind = "warm" if season == "겨울" else "cool" if season == "여름" else None
        return {"kind": kind, "text": f"그날 예보는 아직 안 나와서 {season} 날씨로 쳤슈."}
    snow = 71 <= f["code"] <= 86
    wet = f["pop"] >= 60 or 51 <= f["code"] <= 67 or 80 <= f["code"] <= 82
    avg = (f["hi"] + f["lo"]) / 2
    sky = "눈 예보" if snow else f"비 예보(강수확률 {f['pop']}%)" if wet else \
        f"비 올 수도 있슈({f['pop']}%)" if f["pop"] >= 30 else "비 소식은 없고"
    kind = "warm" if snow or wet or avg <= 7 else "cool" if avg >= 24 else None
    text = f"그날 대전은 {sky}, {f['lo']}~{f['hi']}°래유." + (" 우산 챙겨유." if wet or snow else "")
    return {"kind": kind, "text": text}


def _when_note(state):
    w = state["when"]
    wx = weather_for(w)
    tail = " 뜨끈한 국물 있는 집에 점수 더 줬어유." if wx["kind"] == "warm" else \
        " 시원한 메뉴 있는 집에 점수 더 줬어유." if wx["kind"] == "cool" else ""
    gate = "그 시간에" if w["min"] is not None else "그날"
    return f"{w['label']} 기준으로 {gate} 문 닫는 집은 뺐슈. {wx['text']}{tail}", wx["kind"]


QUESTIONS = {
    "area": "어느 동네로 가셔유?",
    "when": "언제 가셔유? 그날 문 여는 집이랑 날씨 보고 골라 드릴게유.",
    "food": "뭐가 땡겨유?",
    "walk": "얼마나 걸을 수 있어유?",
    "with": "혼자 가셔유, 누구랑 가셔유?",
    "mood": "어떤 분위기가 좋아유?",
    "years": "얼마나 오래된 집이 좋아유?",
}


def _options_walk(state, cands):
    opts = []
    for minutes, label in WALK_OPTIONS:
        n = sum(1 for r in cands if (_walk(state, r)[0] or 9999) <= minutes)
        if 0 < n < len(cands):
            opts.append({"id": f"walk:{minutes}", "label": label, "count": n})
    return opts


def _options_with(state, cands):
    opts = []
    for who, label in WITH_OPTIONS:
        trial = dict(state, exclude_categories=list(state["exclude_categories"]),
                     categories=list(state["categories"]), exclude_moods=list(state["exclude_moods"]))
        _set_with(trial, who)
        n = sum(1 for r in cands if not _excluded(trial, r) and _food_ok(trial, r))
        if n:
            opts.append({"id": f"with:{who}", "label": label, "count": n})
    return opts


def _next_question(state, cands):
    """아직 안 물은 것 중, 후보를 실제로 나눌 수 있는 질문을 고른다.
    순서는 시연 프로토타입과 같이 동네 → 음식 → 걷기 → 동행. 그래도 질문이 남으면 분위기 → 업력."""
    order = []
    if not state["from"] and not state["area"].get("dong") and not state["area"].get("district"):
        order.append("area")  # 지역을 말하지 않으면 가장 먼저 묻는다 (기획서 5-4)
    if not state["when"]:
        order.append("when")  # 미리 계획하는 손님용: 그날 휴무·영업시간·예보를 본다 (12/14)
    if not (state["menus"] or state["categories"]):
        order.append("food")  # "뜨끈한 거"처럼 넓게 말했어도 메뉴를 한 번 묻는다 (기획서 5-2 ②)
    if state["from"] and not state["max_walk_min"]:
        order.append("walk")  # 출발지를 말했을 때만 묻는다
    if not state["with"]:
        order.append("with")
    if not state["moods"]:
        order.append("mood")
    order.append("years")
    for kind in order:
        if kind in state["asked"]:
            continue
        if kind == "area":
            opts = _options_area(state, cands)
        elif kind == "food":
            opts = _options_food(state, cands)
        elif kind == "when":
            opts = _options_when(state, cands)
        elif kind == "walk":
            opts = _options_walk(state, cands)
        elif kind == "with":
            opts = _options_with(state, cands)
        elif kind == "mood":
            opts = _options_tags(cands, MOOD_TAGS)
        else:
            opts = _options_years(cands)
        if len(opts) >= 2 or (kind in ("area", "walk", "years", "when") and opts):
            return kind, opts
    return None, []


# ── 내 취향·인기 점수 (마이페이지 취향 설정·찜·별점) ─────────────────────────────

def _bonus(row):
    """걷는 시간에서 빼 줄 '분'. 취향 태그 겹침 최대 6분, 자주 가는 동네 2분,
    인기(찜 수·평균 별점)는 우선순위에서 '찜 수'를 앞에 둘수록 크게 본다."""
    me = _ME.get()
    hit = [t for t in row["tag_names"] if t in me["tags"]]
    b = min(len(hit), 3) * 2 + (2 if any(t in me["areas"] for t in row["tag_names"]) else 0)
    wx = _WX.get()
    if wx == "warm" and "뜨끈한국물" in row["tag_names"]:
        b += 4
    elif wx == "cool" and re.search(r"냉면|콩국수|밀면|막국수", row["menu_keyword"] or ""):
        b += 4
    pop = me["pop"].get(row["id"])
    if pop:
        weight = (1.5, 1.0, 0.5)[me["priority"].index("likes")]
        stars = (pop["avg"] - 3) * 2 if pop.get("avg") is not None and pop["reviews"] >= 2 else 0
        b += weight * (min(pop["likes"], 6) * 0.5 + stars)
    return b


def _personal_note(row):
    """추천 이유 뒤에 붙일 한 마디: 내 취향 태그 > 별점 > 찜 수."""
    me = _ME.get()
    hit = sorted((t for t in row["tag_names"] if t in me["tags"]), key=lambda t: -me["tags"][t])[:2]
    if hit:
        return "내 취향 " + " ".join("#" + t for t in hit)
    pop = me["pop"].get(row["id"]) or {}
    if pop.get("avg") is not None and pop["reviews"] >= 2:
        return f"별점 {pop['avg']:.1f} ({pop['reviews']}명)"
    if pop.get("likes", 0) >= 3:
        return f"찜 {pop['likes']}명"
    return ""


# ── 추천 3곳 고르기 (기획서 5-2 ④) ────────────────────────────────────────────

def _pick_one(key, pool, state):
    def near(r):
        m = _walk(state, r)[0]
        return m if m is not None else 9999

    if key == "distance":
        # 가장 가까운 집에서 5분 안쪽이면 내 취향·인기가 높은 집을 먼저
        if not pool:
            return None
        nearest = min(near(r) for r in pool)
        close = [r for r in pool if near(r) <= nearest + 5]
        return min(close, key=lambda r: (-_bonus(r), near(r), r["id"]))
    elif key == "price":
        chosen = [r for r in pool if r["is_good_price"]]
    elif key == "hygiene":
        chosen = [r for r in pool if r["is_model_restaurant"] or r["is_food_safe"]]
    elif key == "menu":
        chosen = [r for r in pool if state["menus"] and r["menu_keyword"] in state["menus"]]
    elif key == "years":
        return min(pool, key=lambda r: (r["license_date"], r["id"])) if pool else None
    else:
        chosen = []
    return min(chosen, key=lambda r: (near(r) - _bonus(r), r["id"])) if chosen else None


def _reason(key, row, left):
    """추천 이유: DB에 있는 사실만, 명사형으로 짧게. AI ② 가 이 이유에 살을 붙인다.
    left: 더 가깝거나 더 오래된 집을 이미 보여 줬거나 손님이 넘겼으면 "남은 후보 중"이라고 한다."""
    years = date.today().year - row["license_date"].year
    if key == "distance":
        return f"{left}후보 중 가장 가까운 집"
    if key == "price":
        return "착한가격업소로 지정된 집"  # 메뉴와 가격은 카드의 '가격' 줄에 따로 보인다
    if key == "hygiene":
        return "대전시 모범음식점" if row["is_model_restaurant"] else "식품안심업소"
    if key == "years":
        return f"{left}후보 중 가장 오래된 집 · 인허가 기준 {years}년"
    if key == "menu":
        return f"대표 메뉴 {row['menu_keyword']}"
    return ""


def _item(state, row, criterion, reason, widened=None):
    minutes, name, kind = _walk(state, row)
    return {
        "criterion": {"key": criterion, "label": CRITERIA[criterion]} if criterion else None,
        "nopo": to_public(row),
        "reason": reason,
        "distance_m": minutes * WALK_M_PER_MIN if minutes is not None else None,
        "walk_min": minutes,
        "distance_from": {"name": name, "kind": kind},
        "widened": widened,
    }


def pick_three(state, tiers):
    """tiers = [(넓힌 조건 이름 또는 None, 후보 목록), ...]. 딱 맞는 후보부터 기준별로 한 곳씩 고른다."""
    order = [k for k in state["prefs"] if k in CRITERIA]
    order += [k for k in _ME.get()["priority"] if k in ("distance", "price") and k not in order]
    order += [k for k in ("distance", "price", "hygiene") if k not in order]
    order += [k for k in ("years", "menu") if k not in order]
    items, used, used_keys = [], set(), []
    picked = []
    for widened, pool in tiers:
        pool = [r for r in pool if r["id"] not in used]
        keys = [k for k in order if k not in used_keys] + ["distance", "years"] * 3
        for key in keys:
            if len(items) >= 3 or not pool:
                break
            row = _pick_one(key, pool, state)
            if row is None:
                continue
            better = any(r["license_date"] < row["license_date"] if key == "years"
                         else (_walk(state, r)[0] or 0) < (_walk(state, row)[0] or 0) for r in picked)
            left = "남은 " if better or state["rejected_ids"] else ""
            reason = _reason(key, row, left)
            if key == "distance" and any((_walk(state, r)[0] or 0) < (_walk(state, row)[0] or 0) for r in pool):
                reason = f"{left}가까운 집 중 내 취향·인기에 맞는 집"
            note = _personal_note(row)
            items.append(_item(state, row, key, f"{reason} · {note}" if note else reason, widened))
            picked.append(row)
            used.add(row["id"])
            used_keys.append(key)
            pool = [r for r in pool if r["id"] != row["id"]]
        if len(items) >= 3:
            break
    return items


# 기획서 5-4: 분위기 → 거리 순으로 넓힌다. 그래도 모자라면 음식, 마지막에 대전 전체.
WIDEN_STEPS = [("mood", "분위기"), ("distance", "거리"), ("food", "음식"), ("region", "지역")]


def recommend(state, rows, message, after_another=False):
    """기준별 3곳 추천. 딱 맞는 곳이 모자라면 분위기 → 거리 → 음식 순으로 넓혀 채운다 (기획서 5-4).
    after_another: "다른 데 보여 줘"로 불렸는가. 딱 맞는 곳을 다 넘겼으면 넓히지 않고 기준을 묻는다."""
    # 싫다고 한 집(rejected)은 다시 안 보여 준다. "다른 데"로 넘긴 집(shown)은 이번 추천에서만 뺀다
    rejected = set(state["rejected_ids"]) | (set(state["shown_ids"]) if after_another else set())
    exact = [r for r in candidates(state, rows) if r["id"] not in rejected]
    steps = WIDEN_STEPS
    if after_another:
        # "다른 데"를 누르면 대전 전체로는 넓히지 않는다. 넓힌 후보까지 다 넘겼으면 기준을 묻는다
        steps = [s for s in WIDEN_STEPS if s[0] != "region"]
        wide = candidates(state, rows, relax=tuple(s for s, _ in steps))
        if not any(r["id"] not in rejected for r in wide):
            return priority_question(state)
    elif not exact and candidates(state, rows):
        # 추천한 집을 다 넘김 → "뭐가 제일 중요해유?" (무작위로 끝없이 돌리지 않는다)
        return priority_question(state)

    when_note = None
    if state["when"]:
        when_note, kind = _when_note(state)
        _WX.set(kind)
        if state["when_said"]:
            when_note = None  # 같은 날짜로 다시 추천할 땐 또 말하지 않는다
        state["when_said"] = True
    tiers = [(None, exact)]
    relax, labels = [], []
    if len(exact) < 3:
        for step, label in steps:
            relax.append(step)
            labels.append(label)
            more = [r for r in candidates(state, rows, relax=tuple(relax)) if r["id"] not in rejected]
            tiers.append((label, more))
            if len({r["id"] for _, pool in tiers for r in pool}) >= 3:
                break
    items = pick_three(state, tiers)
    if not items:
        return _reply(state, "이 근처 노포는 여기까지 다 보여 드렸어유. 조건을 바꿔 말하거나 지도에서 찾아 봐유", [])

    used_labels = [lb for lb in labels if any(it["widened"] == lb for it in items)]
    note = None
    if used_labels:
        joined = "·".join(used_labels)
        if exact:
            note = f"딱 맞는 곳이 {len(exact)}곳뿐이라 {joined} 조건을 넓혀 채웠어유."
        else:
            note = f"딱 맞는 곳이 없어서 {joined} 조건을 넓혀 찾았어유."
    ids = [it["nopo"]["id"] for it in items]
    _add(state["shown_ids"], ids)
    state["last_ids"] = ids
    state["phase"] = "result"
    state["pending"] = None
    return {"type": "result", "message": message, "widened_note": note, "when_note": when_note, "items": items,
            "state": state, "examples": AFTER_EXAMPLES}


def priority_question(state):
    state["phase"] = "priority"
    state["pending"] = None
    return {"type": "priority",
            "message": "뭐가 제일 중요해유? 거리, 가격, 위생, 메뉴, 업력, 분위기 중에 골라 줘유.",
            "options": [{"id": i, "label": lb} for i, lb in PRIORITY_OPTIONS],
            "state": state, "examples": []}


def ranked(state, rows, key):
    """고른 기준 하나로 줄 세운 목록 (기획서 5-1 추천 후). 싫다고 한 곳도 다시 줄에 넣지 않는다."""
    rejected = set(state["rejected_ids"])
    pool = []
    # 조건 안에서 줄 세울 곳이 없으면 분위기 → 거리(30분) → 음식 순으로 넓힌다. 대전 전체로는 넓히지 않는다
    for relax in ((), ("mood",), ("mood", "distance"), ("mood", "distance", "food")):
        pool = [r for r in candidates(state, rows, relax) if r["id"] not in rejected]
        if pool:
            break

    def near(r):
        m = _walk(state, r)[0]
        return (m if m is not None else 9999, r["id"])

    if key == "price":
        pool = [r for r in pool if r["is_good_price"]]
    elif key == "hygiene":
        pool = [r for r in pool if r["is_model_restaurant"] or r["is_food_safe"]]
    elif key == "menu":
        # 말한 메뉴가 있으면 그 메뉴 집만, 없으면 대표 메뉴가 알려진 집만
        if state["menus"]:
            pool = [r for r in pool if r["menu_keyword"] in state["menus"]]
        else:
            pool = [r for r in pool if r["menu_keyword"]]
    if key == "years":
        return sorted(pool, key=lambda r: (r["license_date"], r["id"]))
    if key == "mood":
        pool = [r for r in pool if _mood_tags(r)]
        return sorted(pool, key=lambda r: (-len(_mood_tags(r)), r["license_date"], r["id"]))
    return sorted(pool, key=near)


def _mood_tags(row):
    return [t for t in MOOD_RANK_TAGS if t in row["tag_names"]]


def priority_page(state, rows, message):
    key = state["priority"]
    order = ranked(state, rows, key)
    start = state["priority_offset"]
    page = order[start:start + 3]
    if not page:
        state["phase"] = "result"
        return _reply(state, "이 근처 노포는 여기까지 다 보여 드렸어유. 조건을 바꿔 말하거나 지도에서 찾아 봐유", [])
    items = []
    for i, row in enumerate(page):
        rank = start + i + 1
        reason = f"{RANK_LABELS[key]} {rank}위 ({len(order)}곳 중)"
        if key == "mood":
            reason += " · " + " ".join("#" + t for t in _mood_tags(row))
        items.append(_item(state, row, None, reason))
    state["priority_offset"] = start + len(page)
    ids = [it["nopo"]["id"] for it in items]
    _add(state["shown_ids"], ids)
    state["last_ids"] = ids
    return {"type": "result", "message": message, "widened_note": None, "items": items,
            "state": state, "examples": ["다른 데 보여 줘"]}


# ── 응답 ────────────────────────────────────────────────────────────────────

def _reply(state, message, examples=None):
    return {"type": "reply", "message": message, "state": state,
            "examples": AFTER_EXAMPLES if examples is None else examples}


def _ask(state, mode, rows):
    """후보가 3곳 이하이거나 질문을 다 썼으면 추천, 아니면 다음 질문."""
    cands = [r for r in candidates(state, rows) if r["id"] not in set(state["rejected_ids"])]
    if len(cands) <= 3 or state["question_count"] >= MAX_QUESTIONS:
        return recommend(state, rows, "찾아 놨어유.")
    kind, opts = _next_question(state, cands)
    if kind is None:
        return recommend(state, rows, "찾아 놨어유.")
    state["asked"].append(kind)
    state["question_count"] += 1
    state["pending"] = kind
    resp = {"type": "question", "message": f"{_summary(state, cands)} {QUESTIONS[kind]}",
            "state": state, "examples": [], "_options": opts}
    if mode == "choice":
        resp["options"] = opts + [{"id": "any", "label": "상관없음"}, {"id": "other", "label": "그 외 (직접 입력)"}]
    return resp


def _apply_option(state, option_id):
    kind, _, value = option_id.partition(":")
    if kind == "near" and value in LANDMARKS:
        state["from"] = {"key": value, "name": LANDMARKS[value]["name"], "said": False}
        state["max_walk_min"] = NEAR_RADIUS
    elif kind == "district":
        state["area"] = {"district": value, "dong": None}
    elif kind == "when":
        d, _, m = value.partition("@")
        state["when"] = _when(date.fromisoformat(d), int(m) if m else None, WHEN_WORDS.get(int(m)) if m else None) \
            if d != "now" else _now_when()
        state["when_said"] = False
    elif kind == "food":
        _add(state["menus"], [value])
    elif kind == "cat":
        _add(state["categories"], [value])
    elif kind == "tag":
        _add(state["moods"] if value in MOOD_TAGS else state["tags"], [value])
    elif kind == "walk" and value.isdigit():
        state["max_walk_min"] = int(value)
    elif kind == "with" and value in dict(WITH_OPTIONS):
        _set_with(state, value)
    elif kind == "years" and value.isdigit():
        state["min_years"] = int(value)


def _reject(state, p, rows):
    """'첫 번째 좀 멀다' / '다른 데 보여 줘' → 싫다고 한 곳을 빼고, 멀다면 그보다 가까운 곳으로."""
    last = state["last_ids"]
    if p["ordinal"] is not None and p["ordinal"] < len(last):
        targets = [last[p["ordinal"]]]
    else:
        targets = list(last)
    message = "다른 데로 다시 골랐어유."
    if p["far"] or p["ordinal"] is not None:
        # 이유를 말하며 짚은 집은 '싫다고 한 집'. 그냥 "다른 데"는 넘긴 것이라 shown_ids 에만 남는다
        _add(state["rejected_ids"], targets)
    if p["far"]:
        message = "더 가까운 데로 다시 골랐어유. 여기는 어때유?"
        state["prefs"] = ["distance"] + [x for x in state["prefs"] if x != "distance"]
        if state["from"]:
            by_id = {r["id"]: r for r in rows}
            walks = [_walk(state, by_id[i])[0] for i in targets if i in by_id]
            walks = [w for w in walks if w is not None]
            if walks:
                # 멀다고 한 집보다 멀지 않은 곳만. 그런 곳이 하나도 없으면 거리 제한은 그대로 둔다
                trial = dict(state, max_walk_min=min(walks))
                rejected = set(state["rejected_ids"])
                if any(r["id"] not in rejected for r in candidates(trial, rows)):
                    state["max_walk_min"] = min(walks)
                else:
                    message = "그보다 가까운 데는 없어서, 그다음으로 가까운 데로 골랐어유."
    return message


def handle(req, user_id=None):
    """POST /api/chat 의 본체. req 는 dict (session_id, mode, message, option_id, state).
    user_id: 로그인했으면 마이페이지 취향·찜·별점을 추천 점수에 넣는다."""
    me = for_chat(user_id)
    _ME.set(me)
    _WX.set(None)
    # 내가 별점 2점 이하 준 집은 다시 추천하지 않는다
    rows = [r for r in all_confirmed() if r["id"] not in me["disliked"]]
    state = _load_state(req.get("state"))
    again = state["phase"] != "asking"
    resp, context = _decide(req, state, rows)
    options = resp.pop("_options", None)  # 다음 질문일 때만 있다
    # 다음 질문과 기준별 추천만 AI ② 가 말한다. 거절·안내·줄 세운 목록은 정해 둔 문장 그대로 쓴다
    if options or (resp["type"] == "result" and state["phase"] == "result"):
        speak(resp, options, context, again, rows, req.get("session_id"))
    return resp


def _decide(req, state, rows):
    """(응답, 손님 상황). 손님 상황은 AI ① 이 알아들은 것으로, 달수가 말할 때만 쓴다."""
    option_id = req.get("option_id")
    message = (req.get("message") or "").strip()
    if option_id:  # 버튼을 누르면 AI ① 을 건너뛴다 (기획서 4-1 토큰 아끼기)
        return _decide_option(req, state, rows, option_id), ""
    p = (understand(message, state, rows, req.get("session_id")) if message else None) or parse(message, rows)
    if message and not p.get("when"):
        p["when"] = parse_when(message)  # 날짜·시간은 AI ① 이 아니라 규칙이 읽는다
    return _decide_message(req, state, rows, message, p), p.get("context", "")


def _decide_option(req, state, rows, option_id):
    if option_id.startswith("by:"):
        key = option_id[3:]
        if key not in RANK_LABELS:
            return priority_question(state)
        state["priority"] = key
        state["priority_offset"] = 0
        state["phase"] = "priority"
        return priority_page(state, rows, "그 기준으로 줄 세워 봤어유.")
    if option_id == "other":
        return {"type": "question", "message": "편하게 적어 봐유.", "state": state, "examples": []}
    if option_id != "any":
        _apply_option(state, option_id)
    return _ask(state, req.get("mode") or "chat", rows)


def _decide_message(req, state, rows, message, p):
    if state["question_count"] == 0:
        state["question_count"] = 1  # 화면이 보여 준 첫 질문 ("오늘 어떤 상황이셔유?")
        state["asked"].append("first")
    by_ai = p.get("by_ai", False)
    understood = _understood(p)

    if p["outside"] and not (p["place"] or p["districts"] or p["dongs"] or ("대전" in message and not by_ai)):
        return _reply(state, "지금은 대전만 알려 드려유. 대전 어디로 가실지 말해 봐유.", [])
    if p["offtopic"] and not understood:
        return {"type": "refuse", "message": REFUSE, "state": state, "examples": []}
    if p["unknown_data"] and not understood and not (p["far"] or p["another"]):
        return _reply(state, "그건 지도 몰라유. 가기 전에 전화 한번 해 봐유.")
    if p["here"] and not p["place"] and not state["from"] and not (p["districts"] or p["dongs"]):
        return _reply(state, "지금 어디신지 말해 봐유. 대전역, 성심당처럼 말해 주면 거기서 재 볼게유.", [])

    # 추천을 받은 뒤: 더 묻지 않고 바로 다시 추천한다 (기획서 5-1 추천 후)
    if state["phase"] in ("result", "priority"):
        if state["phase"] == "priority" and state["priority"] and (p["another"] and not understood):
            return priority_page(state, rows, "다음 집들이에유.")
        if state["phase"] == "priority" and not p["another"]:
            # "뭐가 제일 중요해유?"에 말로 답함: "가격이요", "분위기 좋은 데"
            key = p["priority"] if by_ai else next((k for pattern, k in PRIORITY_WORDS if _has(pattern, message)), None)
            if key:
                state["priority"] = key
                state["priority_offset"] = 0
                return priority_page(state, rows, f"{dict((i[3:], lb) for i, lb in PRIORITY_OPTIONS)[key]} 기준으로 줄 세워 봤어유.")
        changed = apply_parsed(state, p)
        if p["far"] or p["another"]:
            msg = _reject(state, p, rows)
            state["phase"] = "result"
            # 조건을 바꾸지 않고 "다른 데"만 말했을 때만 '다 넘김'으로 본다
            return recommend(state, rows, msg, after_another=p["another"] and not p["far"] and not changed)
        if changed:
            state["phase"] = "result"
            return recommend(state, rows, "말씀대로 다시 골랐어유.")
        return _reply(state, "어떤 게 맘에 안 드셔유? '좀 멀다', '국물 말고', '다른 데 보여 줘'처럼 말해 봐유.")

    # 묻는 중
    apply_parsed(state, p)
    # "분위기는 상관없어"처럼 미리 말한 것은 다시 묻지 않는다 (AI 가 알아들었을 때만)
    state["asked"] += [k for k in p.get("no_matter", []) if k not in state["asked"]]
    if state["pending"] and state["pending"] not in state["asked"]:
        state["asked"].append(state["pending"])
    if p["far"] or p["another"]:
        return recommend(state, rows, "찾아 놨어유.")
    return _ask(state, req.get("mode") or "chat", rows)
