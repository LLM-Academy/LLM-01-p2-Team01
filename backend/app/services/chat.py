"""추천 챗봇의 규칙 부분 (docs/api.md "추천 챗봇", 통합 기획서 4-1 · 5-1 · 5-2 ④ · 5-4).

규칙이 하는 일: 후보 검색, 보기 만들기, 기준별 3곳까지 고르기, 거리 계산.
AI가 하는 일(AI ① 알아듣기, AI ② 말하기)은 backend/app/agent/ 에 있다.
AI를 쓸 수 없을 때(키 없음, 한도 초과, 오류)는 규칙이 대신한다.
  - AI ① 대신: 아래 parse() 가 낱말을 보고 조건을 찾는다 (정해 둔 낱말만 알아듣는다).
  - AI ② 대신: 정해 둔 문장 틀로 말하고, 추천 이유는 DB 사실로만 짧게 쓴다.
서버는 대화를 저장하지 않는다. 필요한 것은 모두 state 에 담아 화면이 다시 보내 준다.
"""

import csv
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from contextvars import ContextVar
from pathlib import Path
from datetime import date, datetime, timedelta, timezone

from app.agent.speak import SOUP, speak
from app.agent.understand import conditions, understand
from app.services import chat_answers
from app.services.me import for_chat
from app.services.nopo import LANDMARKS, WALK_M_PER_MIN, all_confirmed, to_public

# 이번 요청의 내 취향·인기 점수 (handle 에서 한 번 읽음). state 에 넣지 않는 건 화면으로 돌려보내지 않으려고
_WX = ContextVar("wx", default=None)  # 그날 날씨 종류: warm / cool / None
_ME = ContextVar("me", default={"pop": {}, "tags": {}, "priority": ["distance", "price", "likes"], "areas": [], "disliked": set()})

MAX_QUESTIONS = 4      # 첫 질문 포함 최대 질문 수 (기획서 4-3, CLAUDE.md). 날짜는 묻지 않고 머리 카드에서 정한다
DEFAULT_RADIUS = 30    # 출발지를 말하면 걸어서 30분 안에서 찾는다 (30분 넘으면 "도보 이동 어려움")
LONG_WALK = 20        # 이만큼 걸어도 된다고 하면 추천에서 거리 카드를 맨 뒤로 보낸다
NEAR_RADIUS = 15       # "○○ 근처" 보기를 고르면 걸어서 15분 안
NEXT_DONG_WALK = 10    # 말한 동의 노포에서 걸어서 10분 안이면 옆 동 집도 같이 본다
REFUSE = "그건 제가 잘 모르겠어유. 대전 노포 찾는 건 자신 있으니께 그거 물어봐 줘유."

FIRST_EXAMPLES = [
    "대전역에서 출발, 해장할 국밥",
    "성심당 들렀다가 걸어갈 수 있는 국숫집",
    "6시 반 경기 전에 볼파크 근처 노포",
    "둔산동에서 엄마랑 조용한 저녁",
]
OTHER_AREA = "다른 동네가 좋으면 동네 이름을 말해 줘유."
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
    (r"(?<!서)대전역", "daejeon_station"),
    (r"성심당", "sungsimdang"),
    (r"볼파크|야구장|야구|경기\s*(전|보|보러|끝)|한화", "ballpark"),
]
# 대전역·성심당·볼파크가 아닌 곳은 카카오 로컬 API(장소 검색)로 좌표·동네를 찾는다 (COMPLIANCE 규칙 4: 장소 검색만)
NEAR = r"근처|앞|주변|부근"
# 랜드마크 태그 (pipeline 대전_랜드마크.csv, DB 태그 "○○근처" = 걸어서 10~15분). 대전역·성심당·볼파크는 걷는 시간 칸이 따로 있어 PLACE_WORDS 로 간다
# (말, 이름, 구, 위도, 경도) — 좌표는 같은 CSV 의 카카오 좌표. 거리는 여기서 재고, 근처가 모자라면 같은 구 안에서만 넓힌다
NEAR_TAGS = [
    (r"복합\s*터미널|동부\s*터미널|대전\s*터미널|(?<![가-힣])(?<!남부 )(?:(?:고속|시외)?\s*버스\s*)?터미널", "복합터미널", "동구", 36.35032, 127.43675),
    (r"도마\s*(큰)?\s*시장", "도마시장", "서구", 36.31637, 127.38175),
    (r"유성\s*온천", "유성온천", "유성구", 36.35372, 127.34145),
    (r"충남대|충대", "충남대", "유성구", 36.36188, 127.34463),
    (r"신탄진", "신탄진역", "대덕구", 36.44967, 127.42862),
    (r"용문역", "용문역", "서구", 36.33817, 127.39341),
    (r"중리\s*(전통)?\s*시장", "중리시장", "대덕구", 36.36559, 127.42639),
]
# 지역 별칭 (pipeline 정리 자료 대전_지역별칭.csv 를 app/data 에 복사): '으능정이' → 은행동·대흥동·선화동
def _load_aliases():
    out = []
    with open(Path(__file__).parent.parent / "data" / "area_alias.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            name = re.sub(r"\(.*?\)", "", r["별칭"]).strip()
            dongs = r["동목록"].split()
            if name and dongs:
                out.append((name, dongs, r["구"].split()))
    return sorted(out, key=lambda x: -len(x[0]))  # '충남대 앞'을 '충남대'보다 먼저 본다


ALIASES = _load_aliases()
PLACE_ALIASES = ("카이스트", "시청", "정부청사", "서대전역", "한남대", "대전대", "목원대", "배재대")  # 동네이면서 건물이라 거기서부터 걷는 시간을 잰다
AREA_CHOICES = ("둔산", "유성")  # "어느 동네로 가셔유?" 보기에 더 넣는 동네

OUTSIDE_WORDS = r"세종|청주|천안|공주|논산|계룡|옥천|서울|부산|대구|광주|인천|울산|수원|전주|제주|강릉|여수|경주"
CATEGORY_WORDS = [
    (r"고기|고깃집|구이", "고기"),
    (r"중식|중국집|중화요리", "중식"),
    (r"해산물|생선|횟집", "해산물"),
    (r"분식|떡볶이|김밥", "분식"),
    (r"빵|제과|베이커리|디저트", "제과"),
    (r"(?<![가-힣])술|낮술|안주|한잔|한 잔|소주|맥주|주점", "주점"),
    (r"면\s*요리|면\s*종류|면류|(?<![가-힣])면(?=[은이을도]|\s*(?:요리\s*)?(?:말고|빼|싫|제외|안\s|별로|ㄴㄴ))", "면"),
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
MOOD_SAID = {"백년가게": r"백년|100\s*년", "골목안": r"골목|숨은|숨겨|분위기|감성|운치|정취|레트로|옛날"}  # AI 가 짐작으로 적기 쉬운 것: 이런 말이 있을 때만 믿는다
MOOD_TAGS = ["골목안", "시장통", "넓은가게", "작은가게", "문화유산옆", "대전명물", "2층숨은집", "지하노포", "백년가게"]
# 누구랑 가는지에 어울리는 가게 태그: 순위 가산점에만 쓴다 (빼지는 않는다)
WITH_FIT = {"부모": ("넓은가게", "백년가게", "50년넘은전설"), "여럿": ("넓은가게", "시장통"),
            "혼자": ("작은가게", "골목안"), "연인": ("골목안", "문화유산옆", "2층숨은집"), "친구": ("시장통", "골목안")}
YEARS_OPTIONS = [(50, "50년 넘은 집"), (40, "40년 넘은 집")]
WITH_WORDS = [
    (r"엄마|아빠|부모|어머니|아버지|어머님|아버님|어르신|할머니|할아버지|가족", "부모"),
    (r"혼자|혼밥|혼술", "혼자"),
    (r"친구|동료|회사 사람", "친구"),
    (r"아이(?!고|구)|애들|아기|딸|아들|(?<![가-힣])애(랑|\s*데리|가\s*먹)|(우리|제)\s*애(?![가-힣]{2})", "아이"),
    (r"애인|연인|데이트|여자친구|남자친구|여친|남친|남편|아내|와이프|신랑", "연인"),
    (r"여럿|단체|회식|모임|다같이|다 같이|(?<!\d)([5-9]|[1-9]\d)\s*명", "여럿"),
]
# 누구랑 가는지 묻는 보기 (시연 프로토타입과 같은 4가지)
WITH_OPTIONS = [("혼자", "혼자"), ("친구", "친구·연인"), ("부모", "가족·어른이랑"), ("여럿", "여럿이")]
WALK_OPTIONS = [(10, "10분 안"), (20, "20분 안")]
OUT = (r"(?:냄새\S*\s*(?:안|덜|싫)|말고|말구|대신|[빼뺴](?!지|먹|곡|빼)|뺄|뺐|뺀|제외|싫(?!지\s*않|\S*\s*\S*\s*아니)|별로|아니(?!면)|아닌|없는|피하|피해|사양|취소|금지|패스|노노|ㄴㄴ|그만|관[둬두둘]|지겨|지우|지워|없애"
       r"|필요\s*없|됐(?:고|어|다)|좀\s*(?:그래|\.\.|…)|못\s*(?:먹|드)|안\s*(?:먹|드|땡|당|할)|안\s*들어간(?!\s*\S+\s*(?:싫|말고|빼))|질렸|질려|질린|질리|물려|물린|안\s*(?:돼|되)(?!\S*\?)"
       r"|알레르기|알러지|알레지|(?:어제|그제|방금|아까)\s*먹)")
NEGATION = rf"(?:집|가게|류|요리)?\s*(?:거|것|건|걸|게|종류|쪽)?(?:은|는|이|가|도|만|를|을)?\s*(?:(?:둘|셋)?\s*(?:다|전부|모두)\s*)?{OUT}"  # "매운 거 말고", "해산물 알레르기"
THAT_OUT = rf"(?<![가-힣])(그거|그것|그건|이거|이것|저거|그\s*(집|가게|데|곳)들?|거기|걔네)\S{{0,2}}\s*{OUT}"  # "그거 말고": 앞에서 보여 준 것을 바꿔 달라는 말
THAT_SHOP = r"(?<![가-힣])그\s*(집|가게|데|곳)|거기|다른\s*(데|곳|집|가게)|딴\s*(데|곳|집)|[가-힣]집"  # 가게를 바꾸는 말 ("다른 칼국숫집")
THAT_FOOD = r"다른\s*(거|것|음식|메뉴|종류)|딴\s*(거|음식)|음식|메뉴|먹고\s*싶|땡겨|당겨"  # 음식을 바꾸는 말
ALSO_OUT = rf"(?:집|류)?\s*(?:이랑|랑|하고|와|과|이나|나)\s*[가-힣]{{1,6}}{NEGATION}|(?:,?\s*[가-힣]{{1,6}}){{1,4}}\s+(?:(?:둘|셋)\s*)?(?:다|전부|모두)\s*{OUT}"  # "중국집이랑 분식은 제외", "국밥, 칼국수, 냉면 다 빼고"
ALSO_IN = r"(?:집|류|요리|거|것)?\s*도(?![가-힣])"  # "국밥도": 앞에서 말한 음식에 더한다
PUT_IN = r"추가|포함|더해|더하|끼워|끼우|껴|같이\s*(?:넣|찾|봐)"
PREF_WORDS = [
    (r"싸|싼|저렴|가성비|가격", "price"),
    (r"깨끗|깔끔|위생", "hygiene"),
    (r"가까운|가깝|안\s*멀|거리\S*\s*(더\s*|제일\s*)?중요", "distance"),
    (r"(음식|메뉴)\S*\s*(더\s*|제일\s*)?중요", "menu"),
    (r"오래된|전통|역사|노포다운", "years"),
]
FAR_OK = r"멀어도\s*(돼|되|괜찮|상관|좋)|멀리\s*가도|더\s*걸어도"
# "채식하는 애 빠졌어", "회 먹자던 친구가 못 온대": 그 사람 때문에 넣은 조건은 거둔다
GONE = r"[^.!?,\n]*\S(?:던|는|단)\s*(?:애|친구|사람|분|동생|형|누나|언니|오빠|동료)들?(?:은|는|이|가|도)?\s*(?:빠졌|빠진대|빠지기로|안\s*온|못\s*온|안\s*오|못\s*오|안\s*간대|못\s*간대|취소)\S*"
UNKNOWN_DATA = r"주차|예약|웨이팅|대기|콜키지|반려|애견|와이파이|화장실|카드\s*되"
CRISIS = r"자살|죽고\s*싶|살기\s*싫|극단적\s*선택|목숨\S*\s*끊"
TIRED = r"힘들었|힘든\s*(하루|날)|지쳤|지친다|피곤|고생했"
GLAD = r"월급날|합격|승진|생일(?!집)|기념일|기분\s*(좋|최고)|축하"
SAD = r"우울|슬퍼|슬프|힘들어|외로|헤어졌|헤어져|속상"
GREETING = r"^\W*(hi|hello|hey|하이(?![가-힣])|헬로|안녕|반가|ㅎㅇ|달수)\S*(\s+\S+)?\W*$"  # 인사만 한 짧은 말
OFFTOPIC = r"(글|홍보|소개|리뷰|후기|시|편지|문구|광고)\S*\s*(하나\s*)?(써|작성|만들어)|주식|코인|코딩|프로그래밍|번역|숙제|과제|뉴스|노래|영화|게임|정치|선거|연애 상담|날씨 알려"
ORDINALS = [(r"첫\s*(번|째)|1\s*번|하나", 0), (r"두\s*(번|째)|2\s*번", 1), (r"세\s*(번|째)|3\s*번|마지막", 2)]


SPICY_MENUS = {"두부두루치기", "두루치기", "낙지·쭈꾸미", "닭갈비·닭볶음", "아귀·해물찜", "짜장·짬뽕"}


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
    # AI 를 못 쓸 때도 "맵고 맛있는 거"를 알아듣게: 매운맛은 메뉴가 아니라 매운 메뉴 몇 개로 바꾼다
    spicy = SPICY_MENUS & {r["menu_keyword"] for r in rows}
    for w in ("매운", "맵고", "맵게", "매콤", "얼큰"):
        words.setdefault(w, set()).update(spicy)
    for w, menu in (("밀면", "냉면"), ("돈까스", "돈가스·경양식"), ("만둣국", "만두"), ("파전", "전·막걸리"), ("부침개", "전·막걸리"), ("매운탕", "아귀·해물찜")):
        words.setdefault(w, set()).add(menu)
    return words


def _dongs(rows):
    return sorted({r["dong"] for r in rows if r["dong"]}, key=len, reverse=True)


# 동네 이름 사이에 오면 "둔산/갈마/봉명", "둔산이나 갈마"처럼 이어 말한 것으로 본다
AREA_JOIN = r"동?\s*(?:쪽|근처)?\s*(?:이나|이랑|나|랑|하고|또는|혹은|아니면|[,/·]|\s)\s*"
# '동'을 빼면 다른 뜻으로도 쓰는 이름. "○○ 쪽"이라고 하거나, 동네를 물었을 때의 답이거나, 다른 동네와 이어 말했을 때만 동네로 본다
VAGUE_DONGS = set("은행 문화 대화 대사 오류 중앙 가장 하기 성남 산성 삼성 대성 태평 대별 장안 신대 "
                  "가정 사정 계산 구성 안산 신촌 마산 송정 용산 상대 신일 복용 원정 부수 이사 성북 신상 신하 문지 대정".split())
# 우리 노포가 없을 수도 있는 대전의 동 (법정동과 행정동). 위치는 그때 카카오 주소 검색으로 찾는다
CITY_DONGS = [d + "동" for d in (
    "원 정 중 소제 신안 인 신흥 효 천 가오 대별 이사 대성 장척 소호 구도 삼괴 상소 하소 낭월 판암 삼정 용운 대 자양 가양 용전 성남 홍도 "
    "삼성 추 효평 직 비룡 주산 용계 마산 세천 신상 신하 신촌 사성 내탑 오 주촌 산내 대청 신인 "
    "은행 선화 목 중촌 대흥 문창 석교 호 옥계 부사 용두 오류 태평 유천 문화 산성 사정 안영 구완 무수 침산 목달 정생 어남 금 대사 "
    "복수 변 도마 정림 용문 탄방 둔산 괴정 가장 내 갈마 월평 만년 가수원 도안 관저 흑석 매노 산직 장안 평촌 우명 원정 용촌 봉곡 기성 "
    "원내 교촌 대정 학하 계산 성북 세 송정 방 봉명 구암 덕명 복용 장대 궁 어은 구성 노은 지족 죽 하기 추목 신봉 외삼 안산 반석 수남 "
    "신성 도룡 가정 장 방현 화암 덕진 자운 전민 문지 원촌 탑립 용산 관평 봉산 송강 금고 금탄 신 둔곡 구룡 상대 원신흥 갑 온천 진잠 "
    "오정 대화 읍내 연축 신대 와 법 중리 비래 송촌 이현 갈전 황호 미호 부수 용호 석봉 덕암 목상 문평 신일 신탄진 상서 회덕").split()]
# 이름 뒤에 올 수 있는 말. "중동요리"·"대동소이"처럼 이어지는 낱말은 동네가 아니다
AREA_END = r"(?=$|[^가-힣]|쪽|근처|중에|에|으로|로|이요|요(?!리)|이유|유(?!원)|이나|랑|도\s)"


def _said_areas(message, rows, asked):
    """말한 동네 전부 [(이름, 동 목록, 구 목록)]. '갈마'처럼 '동'을 빼거나 여러 곳을 이어 말해도 알아듣는다.
    노포가 없는 동은 동 목록이 비어 있다. asked: 방금 "어느 동네로 가셔유?"라고 물었나."""
    gu = {r["dong"]: r["district"] for r in rows if r["dong"]}
    areas = {d: ([x for x in gu if gu[x] == d], [d]) for d in DISTRICTS}
    areas |= {n: (d, g) for n, d, g in ALIASES if d not in ([n], [n + "동"])}
    areas["성심당"] = areas["성심당 근처"]
    full = {}
    for dong in [*gu, *CITY_DONGS]:
        here = ([dong], [gu[dong]]) if dong in gu else ([], [])
        for name in (dong, dong[:-1]):
            if len(name) >= 2 and name not in areas:
                areas[name], full[name] = here, dong
    name = "|".join(re.escape(n) for n in sorted(areas, key=len, reverse=True))
    m = re.search(rf"(?<![가-힣])(?:{name})(?:{AREA_JOIN}(?:{name}))+(?:동(?![가-힣]))?{AREA_END}", message)
    if m:
        said = list(dict.fromkeys(re.findall(name, m.group())))
        if not re.search(r"[,/·]|나\s|이나|랑|하고|또는|혹은|아니면", m.group()):
            said = [a for a in said if asked or a not in VAGUE_DONGS]
            # "유성 봉명동", "중구 은행동"처럼 좁혀 말한 것이면 넓은 쪽은 뺀다
            said = [a for a in said if not any(areas[b][0] and set(areas[b][0]) < set(areas[a][0]) for b in said)]
        if said:
            return [(full.get(n, n) if len(said) == 1 else n, *areas[n]) for n in said]
    many = re.findall(r"(?<![가-힣])([가-힣]{1,3}동)(?=\s)", message)
    many = [n for n in dict.fromkeys(many) if n in full]
    if len(many) > 1 and re.search(rf"{many[0]}\s[^,.!?]{{0,12}}(랑|하고|이나|아니면|또는)\s*{many[1]}", message):
        return [(n, *areas[n]) for n in many]  # "선화동 칼국수랑 대흥동 칼국수 중에"
    for n in sorted(full, key=len, reverse=True):
        end = AREA_END
        if n in VAGUE_DONGS:
            end = r"(?=\s*(?:쪽|근처|에서|으로|로\s))" if asked else r"(?=\s*(?:쪽|근처))"
            if asked and re.fullmatch(rf"\s*(?:(?:난|나는|저는|음|그럼)\s+)?{n}\s*(?:에서|으로|로|이요|요|이유|유)?(?:\s*(?:갈\S*|가\S{{1,3}}))?[\s.!~]*", message):
                end = ""
        if re.search(rf"(?<![가-힣]){n}{end}", message):
            return [(full[n], *areas[n])]
    return []


# "어제 회식했더니": 이미 지난 일이라 같이 갈 사람이나 가게 크기가 아니다
PAST_EVENT = r"(어제|그제|엊그제|지난\s*\S+|아까)[^,.!?]{0,10}(회식|모임|단체)\S*"


PEOPLE = r"\d{1,2}\s*분\s*(을|를|이|께서)?\s*(모시|모셔|모실|이서|이랑|오시|오셔)"  # "사장님 4분 모시고"는 걷는 시간이 아니다


TRAIN = r"기차|열차|KTX|SRT|버스|비행기"
SHORT_TIME = r"\d\s*분\s*(밖에|만\s*있|남)|\d\s*분\s*(안|내)에?\s*(먹|끝|해결)"
TRAIN_WALK = 10  # 한 시간 반 안에 기차를 타야 하면 걸어서 10분 안에서 찾는다
# "점심 아니 저녁", "유천동 아니 은행동": 같은 종류를 고쳐 말하면 앞엣것은 버린다
CORRECTED = [rf"(?<![가-힣]){kind}\S{{0,2}}\s*(?:아니다|아니야|아니|아냐)[,\s]+(?=(?:아\s*)?{kind})"
             for kind in (r"(?:아침|점심|저녁|밤)", r"[가-힣]{1,5}[동구]", r"(?:\d+|한|두|세|네|다섯|여섯)\s*명", r"[월화수목금토일]요일", r"(?:오늘|내일|모레)")]
NOT_SPICY = (r"안\s*(매운|매워|맵)|맵지\s*않|(매운|맵|매콤)\S*(\s*(거|것|건|음식))?\S?\s*.{0,14}(안\s*(돼|되|먹|땡)|못|좀\s*그래|별로|싫|말고|빼)"
             r"|순한\s*(거|맛|음식)|(not|no|non|without|less)\S*\s*(too\s*)?spicy")
NO_YEARS = r"\d+\s*년\S{0,3}\s*(넘\S*\s*)?(빼도|안\s*넘어도|아니어도|상관\s*없)|오래\S*\s*(안\s*(돼|됐)\S*도|상관\s*없)"
LIMIT = r"\s*(?:이하|안|미만|까지|이내|으로|밑|언더|정도|대로|대에서|선에서)"


def _budget(text):
    """"만원 이하", "8천원 안으로", "2만 5천원까지" → 원. 없으면 None."""
    if m := re.search(rf"(?<![가-힣\d])(\d{{1,2}})?\s*만\s*(?:(\d)\s*천)?\s*원?{LIMIT}", text):
        return int(m.group(1) or 1) * 10000 + int(m.group(2) or 0) * 1000
    if m := re.search(rf"(?<!\d)(\d)\s*천\s*원?{LIMIT}", text):
        return int(m.group(1)) * 1000
    m = re.search(rf"(?<!\d)(\d{{1,2}},?\d{{3}})\s*원?{LIMIT}", text)
    return int(m.group(1).replace(",", "")) if m else None


def _minutes_left(text):
    """"한 시간 뒤에 기차야" → 60. 없으면 None."""
    if m := re.search(r"(\d|한|두|세)\s*시간\s*(반)?\s*(뒤|후|남|안에)", text):
        return {"한": 1, "두": 2, "세": 3}.get(m.group(1)) * 60 + 30 * bool(m.group(2)) if m.group(1) in "한두세" else int(m.group(1)) * 60 + 30 * bool(m.group(2))
    m = re.search(r"(\d{1,3})\s*분\s*(뒤|후|남)", text)
    return int(m.group(1)) if m else None


def _has(pattern, text):
    return re.search(pattern, text) is not None


def _negated(text, start, end):
    return re.match(rf"{NEGATION}|{ALSO_OUT}", text[end:end + 30]) is not None


def parse(text, rows):
    """말 → 조건. AI ① (agent/understand.py)을 쓸 수 없을 때 대신 쓴다."""
    found = {
        "place": None, "place_said": False, "spot": None, "districts": [], "dongs": [],
        "menus": [], "categories": [], "tags": [], "moods": [],
        "ex_menus": [], "ex_categories": [], "ex_tags": [], "ex_moods": [],
        "with": None, "quiet": False, "prefs": [], "min_years": None, "walk_min": None, "no_price": None, "max_price": None,
        "far": False, "another": False, "ordinal": None,
        "outside": False, "here": False, "unknown_data": False, "offtopic": False, "adding": _has(PUT_IN, text or ""),
    }
    if not text:
        return found
    text = re.sub(PAST_EVENT, " ", text)
    text = re.sub(r"(?<![가-힣])술\S?\s*안\s*(파|하|마시)\S*", "주점 말고", text)
    text = re.sub(r"(?<![가-힣])국[숫수]\s*집", "국수 칼국수집", text)  # 국숫집이라고 하면 칼국수도 찾는다
    text = re.sub(r"국숫(?=\s*집)", "국수", text)  # "칼국숫집"도 칼국수집이다

    for pattern, key in PLACE_WORDS:
        m = re.search(pattern, text)
        if m:
            found["place"] = key
            found["place_said"] = _has(r"에서|출발|도착|내려|인데|있어|있는데", text[m.end():m.end() + 6])
            break
    for d in DISTRICTS:
        # "유성으로", "대덕 쪽": 두 글자 구는 '구' 없이도 알아듣는다 (유성온천은 장소라 뺀다)
        if re.search(rf"(?<![가-힣]){d}(?!청)", text) or (len(d) == 3 and re.search(rf"(?<![가-힣]){d[:2]}(?!\s*온천|구청)", text)):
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
                found["adding"] = found["adding"] or target == plus and re.match(ALSO_IN, text[m.end():]) is not None
                if value not in found[target]:
                    found[target].append(value)

    ends = {}
    for word, menus in _menu_words(rows).items():
        pattern = rf"(?<![가-힣]){word}(?=$|[^가-힣]|[가를랑이도는나요로])" if len(word) == 1 else re.escape(word) + ("(?!탕)" if word == "매운" else "")
        for m in re.finditer(pattern, text):
            ends.setdefault(m.start(), []).append((m.end(), menus))
    for start, hits in ends.items():
        end = max(e for e, _ in hits)  # "순대국밥은 빼고"의 '순대'도 빼 달라는 말이다
        target = "ex_menus" if _negated(text, start, end) else "menus"
        found["adding"] = found["adding"] or target == "menus" and re.match(ALSO_IN, text[end:]) is not None
        for _, menus in hits:
            for menu in menus:
                if menu not in found[target]:
                    found[target].append(menu)
    for menu in [m for m in found["menus"] if m in found["ex_menus"]]:
        if any(not _negated(text, m.start(), m.end()) for w in menu.split("·") for m in re.finditer(w, text)):
            found["ex_menus"].remove(menu)  # "짬뽕 말고 짜장": 둘 다 '짜장·짬뽕'이다
    collect(CATEGORY_WORDS, "categories", "ex_categories")
    collect(FOOD_TAG_WORDS, "tags", "ex_tags")
    collect(MOOD_TAG_WORDS, "moods", "ex_moods")

    for pattern, who in WITH_WORDS:
        if _has(pattern, text):
            found["with"] = who
            break
    m = re.search(r"(\d{2})\s*년\s*(넘|이상|된|짜리|째|도\s*(돼|되|괜찮|좋))", text)
    found["min_years"] = int(m.group(1)) if m else None
    m = re.search(r"(\d{1,2})\s*분\s*(안|이내|거리|정도|까지|내)?", text)
    if _has(SHORT_TIME, text):
        found["walk_min"] = TRAIN_WALK  # "40분밖에 없어"는 40분을 걷겠다는 말이 아니다
    elif m and not re.search(r"시\s*\d{1,2}\s*분", text) and not _has(PEOPLE, text):  # "6시 30분"은 걷는 시간이 아니다
        found["walk_min"] = int(m.group(1))
    elif _has(r"많이\s*(못|안)\s*걷|멀리\S{0,2}\s*못|멀면\s*(안|못|싫|힘)|걷기\s*싫|조금만\s*걷|목발|깁스|다리\S{0,2}\s*(다쳐|다쳤|아파|아프)|걷기\s*힘", text):
        found["walk_min"] = 10
    elif _has(FAR_OK, text):
        found["walk_min"] = DEFAULT_RADIUS
    if _has(NOT_SPICY, text) and not _has(r"못\s*\S+\s*(건|거|것)\S?\s*아니(야|에|고)|안\s*매운\s*\S*\s*(말고|싫)", text):
        found["ex_menus"] += [m for m in sorted(SPICY_MENUS - {"짜장·짬뽕"}) if m not in found["ex_menus"] and not re.search(m.split("·")[0], text)]
        found["menus"] = [m for m in found["menus"] if m not in found["ex_menus"] and (m != "짜장·짬뽕" or _has(r"짜장|자장|짬뽕|중국집|중식", text))]
    if _has(r"(밀가루|글루텐|gluten).{0,8}(못|안\s|안돼|안되|빼|말고|싫|알레르기|알러지|free|끊)", text):
        found["ex_menus"] += [m for m in ("칼국수", "국수", "짜장·짬뽕", "만두", "전·막걸리", "돈가스·경양식") if m not in found["ex_menus"]]
        found["menus"] = [m for m in found["menus"] if m not in found["ex_menus"]]
    if _minutes_left(text) and _has(TRAIN, text):
        found["walk_min"] = TRAIN_WALK if _minutes_left(text) <= 90 else None  # "30분 뒤 기차"는 30분 걷겠다는 말이 아니다
    found["quiet"] = _has(r"조용|시끄러", text)
    for pattern, key in PREF_WORDS:
        if _has(pattern, text):
            found["prefs"].append(key)

    if _has(r"싸\s*보이|싼\s*티|저렴해\s*보이|고급|번듯|근사한|격식|(너무|좀)\s*허름", text):
        found["no_price"] = "strict"
    elif _has(r"비싸도|비싼\s*(데|곳|집)?\S{0,2}\s*(괜찮|상관|좋)|(돈|가격)\S{0,2}\s*(상관\s*없|안\s*따|(신경|걱정)\s*(안|마|쓰지|하지))", text):
        found["no_price"] = "any"
    found["max_price"] = _budget(text)
    if found["no_price"]:
        found["prefs"] = [k for k in found["prefs"] if k != "price"]

    found["far"] = _has(r"멀|먼\s*데|가까운\s*데로|더\s*가까", text) and not _has(r"안\s*멀|멀리\S{0,2}\s*못|멀면\s*(안|못|싫|힘)|멀어도", text)
    found["another"] = _has(r"다른\s*(데|곳|집|거|[가-힣]+집)|딴\s*(데|곳|집)|또\s*(보여|추천)|더\s*(보여|추천)", text)
    for pattern, idx in ORDINALS:
        if _has(pattern, text):
            found["ordinal"] = idx
            found["another"] = found["another"] or _has(r"별로|싫|맘에\s*안|마음에\s*안|[빼뺴](?!지)|뺄|제외|말고|가\s*봤(?!.*좋)", text)  # "두 번째는 별로", "첫 번째는 가 봤어"
            break
    found["here"] = _has(r"여기서|여기\s*근처|내\s*근처|^\s*근처|가까운\s*데", text)
    found["when"] = parse_when(text)
    found["unknown_data"] = _has(UNKNOWN_DATA, text)
    found["offtopic"] = _has(OFFTOPIC, text)
    return found


def _understood(p):
    """조건으로 쓸 만한 걸 하나라도 알아들었나."""
    keys = ["place", "districts", "dongs", "menus", "categories", "tags", "moods",
            "ex_menus", "ex_categories", "ex_tags", "ex_moods", "with", "quiet", "prefs", "min_years", "walk_min", "when", "no_price", "max_price"]
    return any(p.get(k) for k in keys)


# ── state ───────────────────────────────────────────────────────────────────

def new_state():
    return {
        "from": None, "area": {"district": None, "dong": None},
        "menus": [], "categories": [], "exclude_categories": [], "exclude_menus": [],
        "tags": [], "exclude_tags": [], "moods": [], "exclude_moods": [],
        "with": None, "min_years": None, "max_walk_min": None,
        "prefs": [], "asked": [], "question_count": 0, "pending": None,
        "phase": "asking", "shown_ids": [], "rejected_ids": [], "last_ids": [], "cautions": [],
        "priority": None, "priority_offset": 0,
        "when": None, "when_said": False, "said_summary": None,
        "side": None,      # 두 갈래 추천에서 손님이 고른 쪽: menu(음식) / distance(거리)
        "no_price": None,  # any: 비싸도 된다 / strict: 싸 보이면 안 된다
        "diet_out": [],    # 채식·돼지고기 때문에 우리가 뺀 음식. 그 사람이 빠지면 이것만 되돌린다
        "walk_said": None, # 손님이 직접 말한 걷는 시간. max_walk_min 은 "더 가까운 데"로도 줄어들어서 따로 둔다
        "max_price": None, # "만원 이하"
        "first": None,     # 처음 추천할 때의 조건. "처음 말한 대로 해"에 되돌린다
        "focus": None,     # 손님이 마지막으로 짚은 집. 다음 말의 "거기", "그 집"
        "hint": None,      # 방금 알려 준 동네. "그럼 거기로"
        "picks": [],       # 추천한 집 묶음을 차례로 [[id, ...], ...]. "아까 처음 추천한 데 다시 보여 줘"에 쓴다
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


MEATS = {"삼겹살", "갈비", "소고기", "오리", "닭갈비·닭볶음", "곱창·막창", "족발·보쌈", "치킨·통닭"}  # 고깃집에서 파는 메뉴


def _set_with(state, who):
    """누구랑 가는지. 데이터에 '조용함'·'가게 크기'가 따로 없어 태그와 업종으로 대신한다 (기획서 5-2 ③)."""
    before, state["with"] = state["with"], who
    if before == "여럿" and who != "여럿":
        _remove(state["exclude_moods"], ["작은가게"])
    if who == "부모":
        # 어른과 가면 조용한 곳: 시끄럽기 쉬운 주점·고깃집을 뺀다. 고기나 술을 먹자고 직접 말했으면 빼지 않는다
        said = state["categories"] + (["고기"] if set(state["menus"]) & MEATS else [])
        _add(state["exclude_categories"], [c for c in ("주점", "고기") if c not in said])
    elif who == "아이" and "주점" not in state["categories"]:
        _add(state["exclude_categories"], ["주점"])
    elif who == "여럿":
        _add(state["exclude_moods"], ["작은가게"])


def apply_parsed(state, p):
    """알아들은 조건을 state 에 더한다. 앞에서 말한 조건은 그대로 둔다."""
    changed = False
    if p["place"]:
        if state["walk_said"] and (state["from"] or {}).get("key") != p["place"]:
            state["max_walk_min"] = state["walk_said"]  # 출발지가 바뀌어도 "10분 안"은 그대로다
        state["from"] = {"key": p["place"], "name": LANDMARKS[p["place"]]["name"], "said": p["place_said"]}
        if state["area"].get("spot") and not state["area"]["district"] or state["area"].get("near"):
            state["area"] = {"district": None, "dong": None}  # "서대전역" 뒤에 "대전역으로 갈래": 앞에서 말한 건물은 잊는다
        changed = True
    if p.get("spot_area"):
        sp = p["spot_area"]
        state["area"] = {"district": None, "dong": sp.get("dong"), "spot": sp}
        changed = True
    elif p.get("near"):
        _, name, gu, lat, lng = p["near"]
        state["area"] = {"district": gu, "dong": None, "near": name, "spot": {"name": name, "lat": lat, "lng": lng}}
        changed = True
    elif p.get("alias"):
        name, dongs, gus = p["alias"]
        state["area"] = {"district": None, "dong": None, "dongs": dongs, "alias": name, "districts": gus}
        g = _geocode(name) if name in PLACE_ALIASES else None
        if g and g["daejeon"]:
            if not p["place"]:
                state["from"] = None  # "대전역" 뒤에 "서대전역으로": 대전역에서 재지 않는다
            state["area"]["spot"] = {"name": name, "lat": g["lat"], "lng": g["lng"], "exact": True}
        changed = True
    elif p["dongs"]:
        dong, district = p["dongs"][0]
        state["area"] = {"district": district, "dong": dong}
        if p.get("dong_spot"):
            state["area"]["spot"] = p["dong_spot"]  # walk 가 없어 거르지는 않고, 카드 거리만 여기서 잰다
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
        _remove(state[s_minus], p[plus])  # 빼 달라던 것을 다시 찾으면 빼기를 거둔다 ("고기 말고" → "그냥 고기")
        _remove(state[s_plus], p[minus])
        _add(state[s_minus], p[minus])
    if "뜨끈한국물" in p["ex_tags"]:  # "국물 말고"면 앞에서 고른 국밥도 잊는다. 남겨 두면 맞는 집이 하나도 없다
        _remove(state["menus"], [m for m in state["menus"] if re.search(SOUP, m) and m not in p["menus"]])
    if "뜨끈한국물" in p["tags"]:  # "냉면" 뒤에 "뜨끈한 걸로"면 냉면은 잊는다
        _remove(state["menus"], [m for m in state["menus"] if re.search(COLD_MENU, m) and m not in p["menus"]])
    if set(p["menus"]) & MEATS and "고기" not in p["ex_categories"]:
        _remove(state["exclude_categories"], ["고기"])
    if p["with"]:
        _set_with(state, p["with"])
        changed = True
    if p["walk_min"]:
        state["max_walk_min"] = state["walk_said"] = p["walk_min"]
        changed = True
    if p["min_years"]:
        state["min_years"] = p["min_years"]
        changed = True
    if p.get("max_price"):
        state["max_price"] = p["max_price"]
        changed = True
    if p["quiet"]:
        # 조용한지는 데이터에 없다. 시끄럽기 쉬운 업종(주점·고깃집)을 빼는 방식으로 고른다 (기획서 5-2 ③)
        loud = ["고기"] if "주점" in state["categories"] else ["주점", "고기"]  # 술집을 찾다가 "조용한 데"면 조용한 술집이다
        _add(state["exclude_categories"], loud)
        _remove(state["categories"], loud)
        changed = True
    if p.get("when"):
        w = dict(p["when"])
        date_said, word, marked = w.pop("_date_said", True), w.pop("_word", None), w.pop("_marked", True)
        if not date_said and state["when"]:
            # 시간만 말했으면 앞에서 정한 날짜는 그대로 둔다 ("12/19 11:30" 뒤에 "3시")
            w = _when(date.fromisoformat(state["when"]["date"]), w["min"], word)
        elif date_said and w["min"] is None and state["when"] and state["when"]["label"] != "지금":
            # 날짜만 바꿨으면 앞에서 정한 시간은 그대로 둔다 ("토요일 저녁 7시" 뒤에 "일요일로")
            w = _when(date.fromisoformat(w["date"]), *_said_time(state["when"]))
        state["when"] = _not_past(w, word, marked, date_said)
        state["when_said"] = False
        changed = True
    if p.get("no_price"):
        state["no_price"], state["max_price"] = p["no_price"], None
        _remove(state["prefs"], ["price"])
        changed = True
    elif "price" in p["prefs"]:
        state["no_price"] = None  # 다시 싼 데를 찾는다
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
    spot = state["area"].get("spot")
    if spot and row.get("lat") and row.get("lng"):
        return _walk_from(spot["lat"], spot["lng"], row), spot["name"], "said"
    best = min(LANDMARKS.items(), key=lambda kv: row[kv[1]["column"]] if row[kv[1]["column"]] is not None else 9999)
    return row[best[1]["column"]], best[1]["name"], "landmark"


DISHES = {"라면": r"(?<![가-힣])(떡|짬뽕|해물)?라면", "수제비": r"수제비", "콩나물국밥": r"콩나물\s*국밥", "닭발": r"닭발",
          "죽": r"(?<![가-힣])(전복|호박|팥|닭|야채|녹두|옥수수)?죽(?![겠도음순을는인여])", "피자": r"피자(?!빵|돈)|이탈리안|이태리", "콩국수": r"콩\s*국수", "매운탕": r"매운탕",
          "초밥": r"(?<!유부)초밥|스시", "스테이크": r"스테이크", "스파게티": r"파스타|스파게티", "햄버거": r"버거"}  # 대표 메뉴 분류에 없어 가게 메뉴판에서 찾는 음식


# 대표 메뉴 이름 그대로는 메뉴판에서 못 찾거나 엉뚱한 것까지 찾는 음식. 여기 없으면 '·'로 나눈 이름 그대로 찾는다
ON_BOARD = {"죽": r"(?<!동)죽(?!순)", "초밥": r"(?<!유부)초밥", "스테이크": r"(?<!두부 )스테이크", "햄버거": r"버거", "피자": r"피자(?!빵|돈)", "찌개·백반": r"찌개|백반", "순대": r"순대(?!국)", "갈비": r"갈비(?!탕|찌개|만두)", "회": r"(모[듬둠]|광어|우럭|도미|활어)\s*회",
            "소고기": r"등심(?!\s*돈)|한우\s*(구이|모듬|육회|소고기)|소고기", "돈가스·경양식": r"돈[가까]스(?!\s*김밥)|함박", "짜장·짬뽕": r"(짜장|짬뽕)(?!\s*라면)", "낙지·쭈꾸미": r"낙지|[쭈주]꾸미", "아귀·해물찜": r"(아귀|아구|해물)\s*찜",
            "설렁탕·곰탕": r"설렁탕|곰탕", "분식": r"떡볶이|김밥|라볶이", "닭갈비·닭볶음": r"닭\s*갈비|닭\s*볶음|닭도리", "전·막걸리": r"파전|부침개|막걸리|빈대떡"}
NOODLES = r"국수|냉면|밀면|짬뽕|짜장|자장|우동|소바|쫄면|수제비|라면|울면|기스면"


def _dish(state, row):
    """대표 메뉴는 아니지만 메뉴판에 있는 음식 이름. 사리나 후식으로만 파는 집은 아니다."""
    board = [m["name"] for m in row.get("menus") or [] if not re.search(r"사리|후식|추가|셀프", m["name"])]
    if "fish" in state["cautions"]:
        board = [name for name in board if not re.search(chat_answers.FISH_WORDS, name)]  # 해산물 알레르기에 "여기도 삼선짜장 팔아유"라고 하지 않는다
    for want in state["menus"] + ["면"] * ("면" in state["categories"] and row["category"] != "면"):
        if want == row["menu_keyword"]:
            return None
        out = [w for m in state["exclude_menus"] for w in m.split("·") if len(w) > 1 and w not in want]
        pattern = NOODLES if want == "면" else ON_BOARD.get(want) or "|".join(map(re.escape, want.split("·")))
        names = board + [row["name"]] if want in DISHES and len(want) > 2 else board  # 강촌매운탕처럼 이름에만 적힌 집
        found = next((name for name in names if re.search(pattern, name) and not any(w in name for w in out)), None)  # "칼국수 말고 국수"에 칼국수를 내밀지 않는다
        if found:
            return want if want in DISHES else re.sub(r"\s*\(.*?\)|\s*[(\[].*$", "", found).strip() or want
    if "해장" in state["tags"] and not state["menus"] and "해장" in row["tag_names"] and row["category"] != "밥·국":
        # 육개장도 파는 고깃집은 국밥집 다음에, 무엇으로 해장하는지 밝혀서 보여 준다
        soup = next((m for name in board if (m := re.search(r"[가-힣]*(해장국|국밥|육개장|선지국|곰탕|짬뽕|[가-힣]탕)", name))), None)
        return soup and soup.group()
    return None


def based_walk(state):
    """손님이 말한 곳에서 걷는 시간을 잴 수 있는가. 동네 이름만 말했으면 잴 수 없다."""
    return bool(state["from"] or state["area"].get("spot"))


def _main_food(state, row):
    """찾는 음식이 주된 집인가. 메뉴판에만 있는 집은 이 집들 다음에 보여 준다."""
    return row["menu_keyword"] in state["menus"] or row["category"] in state["categories"] or not _dish(state, row)


COLD_MENU = r"냉면|밀면|막국수|콩국수|물회"


def _cold(row):
    return bool(re.search(COLD_MENU, f'{row["menu_keyword"] or ""} {row["name"]}'))


SPECIALTY_WALK = 20  # 대표 메뉴인 집이 이보다 멀면, 그 메뉴를 파는 가까운 집을 먼저 보여 준다


def _food_rank(state, row):
    """0: 대표 메뉴인 집, 1: 그 메뉴도 파는 집, 2: 걸어서 20분이 넘는 집. 손님이 더 걸어도 된다고 했으면 그 시간까지 본다."""
    minutes = _walk(state, row)[0]
    if based_walk(state) and (minutes is None or minutes > max(SPECIALTY_WALK, state["max_walk_min"] or 0)):
        return 2
    return 0 if _main_food(state, row) else 1


def _food_ok(state, row):
    menus, cats, tags = state["menus"], state["categories"], state["tags"]
    if not (menus or cats or tags):
        return True
    if "뜨끈한국물" in tags and _cold(row) and row["menu_keyword"] not in menus:
        return False  # 데이터에서 냉면집에도 '뜨끈한국물'이 붙어 있어서, 뜨끈한 걸 찾으면 찬 면은 뺀다
    if "찌개·백반" in menus and not row["menu_keyword"] and "한정식" in (row.get("menu_info") or ""):
        return True  # 대표 메뉴가 없는 백반·한정식집
    if row["menu_keyword"] in menus or row["category"] in cats or _dish(state, row):
        return True
    return not menus and any(t in row["tag_names"] for t in tags)  # "칼국수, 멸치육수로"에 국물 있는 두부두루치기집까지 넣지 않는다


def _prices(row):
    """한 끼 값으로 볼 만한 가격. 공깃밥·음료는 뺀다."""
    menus = [m for m in row.get("menus") or [] if m["price"] and m["price"] >= 4000]
    return [m["price"] for m in menus if m["is_main"]] or [m["price"] for m in menus]


def _excluded(state, row):
    return ((state["max_price"] and _prices(row) and min(_prices(row)) > state["max_price"])  # 가격을 모르는 집은 남기고, 모른다고 알린다
            or row["category"] in state["exclude_categories"]
            or (state["no_price"] == "strict" and row["is_good_price"])
            or row["menu_keyword"] in state["exclude_menus"]
            or ("뜨끈한국물" in state["exclude_tags"] and _has(SOUP, row.get("good_price_menu") or ""))  # 태그가 없어도 착한가격 메뉴가 칼국수인 집
            or any(t in row["tag_names"] for t in state["exclude_tags"])
            or ("pork" in state["cautions"] and chat_answers.sells_pork(row))
            or ("fish" in state["cautions"] and chat_answers.sells_fish(row))
            or any(t in row["tag_names"] for t in state["exclude_moods"]))


def _dong_names(state):
    area = state["area"]
    return area.get("dongs") or ([area["dong"]] if area.get("dong") else [])


_SPOTS = ContextVar("spots", default={})  # 동 → 그 동 노포들의 좌표 (handle 에서 한 번 만든다)
_BESIDE = {}  # (집 좌표, 동) → 옆 동 집인가. 좌표는 그대로라 한 번만 잰다


def _beside(state, row):
    """말한 동은 아니지만 바로 옆인가. 말한 건물에서 걸어서 15분 안이거나, 그 동의 노포에서 10분 안."""
    if not row.get("lat"):
        return False
    spot = state["area"].get("spot")
    if spot and _walk_from(spot["lat"], spot["lng"], row) <= NEAR_RADIUS:
        return True
    for dong in _dong_names(state):
        key = (row["lat"], row["lng"], dong)
        if key not in _BESIDE:
            _BESIDE[key] = any(_walk_from(lat, lng, row) <= NEXT_DONG_WALK for lat, lng in _SPOTS.get().get(dong, ()))
        if _BESIDE[key]:
            return True
    return False


def _area_ok(state, row, relax=()):
    """지역 조건. 'distance' 로 넓히면 동 → 같은 구, 걷는 시간 → 30분. 'region' 이면 대전 전체."""
    if "region" in relax:
        return True
    area = state["area"]
    spot = area.get("spot") or {}
    # 걷는 시간을 말했으면 동네를 바꿔도 거기서부터 그 시간 안에서 찾는다. 건물·랜드마크 근처일 때만 잴 수 있다
    said = None if state["from"] or not (spot.get("walk") or spot.get("exact") or area.get("near")) else state["walk_said"]
    if spot and (said or spot.get("walk")) and "distance" not in relax:
        if not row.get("lat") or _walk_from(spot["lat"], spot["lng"], row) > (said or spot["walk"]):
            return False
    if area.get("near") and not said and "distance" not in relax and f"{area['near']}근처" not in row["tag_names"]:
        return False
    dongs = _dong_names(state)
    if not (dongs and (row["dong"] in dongs or _beside(state, row))):  # 바로 옆 동은 구가 달라도 같이 본다
        if dongs and "distance" not in relax:
            return False
        if area.get("districts") and row["district"] not in area["districts"]:
            return False  # 별칭 동네가 모자라 넓혀도 그 구 안에서만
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
    when = state["when"] or _now_when()  # 날짜·시간을 안 정했으면 지금 문 연 집만
    out = []
    for r in rows:
        if _excluded(state, r):
            continue
        if "food" not in relax and not _food_ok(state, r):
            continue
        if "food" in relax and r["category"] == "제과" and not _food_ok(state, r):
            continue  # 술집·고깃집을 찾았는데 대신 빵집을 내밀지 않는다
        if "mood" not in relax and state["moods"] and not any(t in r["tag_names"] for t in state["moods"]):
            continue
        if state["min_years"] and date.today().year - r["license_date"].year < state["min_years"]:
            continue
        if not _area_ok(state, r, relax):
            continue
        if _closed_at(r, when):
            continue
        out.append(r)
    return out


def _food_group(row):
    return ("food", row["menu_keyword"]) if row["menu_keyword"] else ("cat", row["category"])


# ── 질문 ────────────────────────────────────────────────────────────────────

def _where(state):
    """지금 찾는 곳: '대전역 근처', '둔산 쪽', '은행동'. 안 정했으면 '대전'."""
    area = state["area"]
    if state["from"]:
        return f"{state['from']['name']} 근처"
    if area.get("spot") and area["spot"].get("walk"):
        return f"{area['spot']['name']} 근처"
    if area.get("near"):
        return f"{area['near']} 근처"
    if area.get("alias"):
        return f"{area['alias']} 쪽"
    return f"{area['dong']} 근처" if area.get("dong") else area.get("district") or "대전"


def _summary(state, cands):
    """'대전역 근처에 노포가 14곳 있어유. 50년 넘은 집도 둘 있고.'"""
    where = _where(state) + "에"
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
    else:
        # 대전역·성심당·야구장만 있으면 그중에서만 골라야 하는 줄 안다. 자주 가는 동네도 보기에 넣는다
        for name, dongs, _ in ALIASES:
            n = sum(1 for r in cands if r["dong"] in dongs)
            if name in AREA_CHOICES and n:
                opts.append({"id": f"alias:{name}", "label": f"{name} 쪽", "count": n})
    return opts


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
    # "토요일 말고 일요일", "점심에서 저녁으로": 그만둔 날짜·시간은 버린다
    text = re.sub(r"([월화수목금토일]요일|오늘|내일|모레|주말|아침|점심|저녁)(은|는|이|에)?\s*(말고|말구|아니고|아니라|에서(?=\s*\S+(로|으로)\s*(바|변|옮|미|당)))", " ", text)
    text = re.sub(r"(오늘|내일|모레|[월화수목금토일]요일)\s*(은|에|도)?\s*(아침\S*\s*|새벽\S*\s*|일찍\s*)?(출근|회의|시험|수업|학교|근무|검진)\S*", " ", text)  # "술은 안 돼 내일 출근"
    text = re.sub(r"(크리스마스\s*)?이브", "12월 24일", text)
    text = re.sub(r"크리스마스|성탄절", "12월 25일", text)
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
    minute, word, marked = None, None, True
    # "3시 기차 타야 해": 떠나는 시각이지 밥 먹으러 갈 시각이 아니다
    tm = None if _has(r"경기|야구|직관|기차|열차|KTX|SRT|ITX|버스|비행기|공항", text) else re.search(r"(오전|오후|새벽|아침|낮|점심|저녁|밤)?\s*(?:에\s*)?(\d{1,2})\s*시(?!간)\s*(?:(반)|(\d{1,2})\s*분)?", text)
    if tm:
        h = int(tm.group(2))
        part, marked = tm.group(1), bool(tm.group(1))
        if part in ("오전", "새벽", "아침") or (part == "밤" and (h == 12 or h <= 5)):
            h = 0 if h == 12 else h  # "밤 12시", "새벽 1시"는 다음 날로 넘어간 시각. 날짜는 _not_past 가 넘긴다
        elif h < 12 and (part in ("오후", "저녁", "밤") or h <= (6 if part else 9)):
            h += 12
        minute = min(h, 23) * 60 + (30 if tm.group(3) else min(int(tm.group(4) or 0), 59))
    else:
        for pattern, m in ((r"아침", 480), (r"점심|낮에", 720), (r"저녁", 1110), (r"야식|밤에|늦게|심야", 1260)):
            if _has(pattern, text):
                minute, word = m, WHEN_WORDS[m]
                break
    if off is None and minute is None:
        return None
    w = _when(today + timedelta(days=off or 0), minute, word)
    return dict(w, _date_said=off is not None, _word=word, _marked=marked)


def _said_time(when):
    """(분, 시간대 말). "오늘 저녁"을 지금 시각으로 고쳐 뒀어도 날짜를 옮기면 다시 저녁(18:30)으로 본다."""
    return next(((m, word) for m, word in WHEN_WORDS.items() if when["label"].endswith(word)), (when["min"], None))


def _not_past(w, word, marked, date_said):
    """오늘 이미 지난 시각으로 찾지 않게 고친다. 저녁 8시에 "점심" → 내일 점심, "11시" → 밤 11시, "새벽 1시" → 내일 새벽 1시."""
    n = datetime.now(KST)
    now = n.hour * 60 + n.minute
    if w["label"] == "지금" or w["min"] is None or w["date"] != n.date().isoformat() or w["min"] >= now:
        return w
    if word and now < w["min"] + 180:
        return dict(w, min=now)  # 점심때 한창인데 "점심": 지금부터 문 연 집
    if not marked and w["min"] < 720 and w["min"] + 720 >= now:
        return _when(n.date(), w["min"] + 720)
    late = _when(n.date() + timedelta(days=1), w["min"], word)
    if w["min"] >= 360 and date_said:
        late["past"] = w["label"]  # "오늘 점심"이라고 콕 집었으면 왜 내일로 봤는지 알려 준다
    return late


def _hhmm(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


_T = r"(\d{1,2}:\d{2})"
_DAYSPEC = r"(매일|평일|주말|[월화수목금토일](?:\s*[~\-·,]\s*[월화수목금토일])*)"


def _days(spec):
    """'월~토', '토·일', '평일', '매일' → 요일 번호 목록 (월=0)."""
    spec = spec.replace(" ", "")
    if spec == "매일":
        return list(range(7))
    if spec == "평일":
        return list(range(5))
    if spec == "주말":
        return [5, 6]
    m = re.fullmatch(r"([월화수목금토일])[~\-]([월화수목금토일])", spec)
    if m:
        a, b = DAYS.index(m.group(1)), DAYS.index(m.group(2))
        return [(a + i) % 7 for i in range((b - a) % 7 + 1)]
    return [DAYS.index(c) for c in re.findall(r"[월화수목금토일]", spec)]


def naver_closed(text, d, minute):
    """네이버 플레이스 영업시간 글("월~토 11:30~21:00 / 일 정기휴무 (매주 일요일) / 브레이크 15:00~17:00")로
    그날·그 시간에 문을 닫았는지. True / False, 못 읽으면 None. 격주 휴무·명절 안내 같은 글은 무시한다."""
    hours, breaks, last = {}, {}, None
    wd = d.weekday()
    for seg in re.split(r"\s+/\s+|\s*｜\s*", text):
        seg = seg.strip()
        if not seg:
            continue
        if "휴무" in seg or "쉬" in seg:
            if "격주" in seg or "정상" in seg:
                continue
            for mo, dd in re.findall(r"\((\d{1,2})/(\d{1,2})\)", seg):  # 토(12/19) 휴무: 그날만
                if (d.month, d.day) == (int(mo), int(dd)):
                    return True
            nth = re.search(r"매달\s*([\d,\s]+)번째\s*([월화수목금토일])요일", seg)
            if nth:
                if DAYS[wd] == nth.group(2) and (d.day - 1) // 7 + 1 in {int(x) for x in re.findall(r"\d", nth.group(1))}:
                    return True
                continue
            weekly = re.search(r"매주\s*([월화수목금토일])요일", seg) or \
                re.fullmatch(r"([월화수목금토일])(?:요일)?\s*(?:정기)?휴무", seg)
            if weekly and DAYS[wd] == weekly.group(1):
                return True
            continue
        m = re.fullmatch(_DAYSPEC + r"?\s*브레이크(?:\s*타임)?\s*" + _T + r"\s*~\s*" + _T, seg)
        if m:
            for i in (_days(m.group(1)) if m.group(1) else range(7)):
                breaks[i] = (_hhmm(m.group(2)), _hhmm(m.group(3)))
            continue
        m = re.fullmatch(r"라스트\s*오더\s*" + _T, seg)
        if m:
            last = _hhmm(m.group(1))
            continue
        m = re.fullmatch(_DAYSPEC + r"?\s*" + _T + r"\s*~\s*" + _T, seg)
        if m:
            for i in (_days(m.group(1)) if m.group(1) else range(7)):
                hours[i] = (_hhmm(m.group(2)), _hhmm(m.group(3)))
    if minute is None or wd not in hours:
        return False if hours or breaks else None
    o, c = hours[wd]
    if wd in breaks and breaks[wd][0] <= minute < breaks[wd][1]:
        return True
    if last is not None and last > o and minute >= last and (c > o or minute < c + 1440):
        return True
    return not (o <= minute < c) if c > o else not (minute >= o or minute < c)


def _closed_at(row, when):
    """그날·그 시간에 문을 닫았나. 네이버 플레이스 영업시간(nopo_hours)이 있으면 그걸, 없으면 관광공사 정보를 본다.
    정보가 없거나 '첫째·셋째'처럼 주마다 다른 휴무는 열었다고 본다."""
    d = date.fromisoformat(when["date"])
    if row.get("naver_hours"):
        found = naver_closed(row["naver_hours"], d, when["min"])
        if found is not None:
            return found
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


# 대전 16일 예보 {날짜: {"code", "hi", "lo", "pop"}}. 화면이 받아서 보낸다: 배포 서버에서 Open-Meteo 를 부르면 자주 거절당한다
_FORECAST = ContextVar("forecast", default={})


def weather_for(when):
    """{"kind": "warm"(뜨끈한 게 좋은 날) | "cool"(시원한 게 좋은 날) | None, "text": 손님에게 할 말}."""
    d = date.fromisoformat(when["date"])
    f = _FORECAST.get().get(when["date"])
    if not f:
        season = "겨울" if d.month in (12, 1, 2) else "봄" if d.month <= 5 else "여름" if d.month <= 8 else "가을"
        kind = "warm" if season == "겨울" else "cool" if season == "여름" else None
        return {"kind": kind, "text": f"그날 예보가 없어서 {season} 날씨로 쳤어유."}
    snow = 71 <= f["code"] <= 86
    wet = f["pop"] >= 60 or 51 <= f["code"] <= 67 or 80 <= f["code"] <= 82
    avg = (f["hi"] + f["lo"]) / 2
    sky = "눈 예보" if snow else f"비 예보(강수확률 {f['pop']}%)" if wet else \
        f"비 올 수도 있어유({f['pop']}%)" if f["pop"] >= 30 else "비 소식은 없고"
    kind = "warm" if snow or wet or avg <= 7 else "cool" if avg >= 24 else None
    text = f"그날 대전은 {sky}, {f['lo']}~{f['hi']}°래유." + (" 우산 챙겨유." if wet or snow else "")
    return {"kind": kind, "text": text}


def _when_note(state):
    w = state["when"]
    wx = weather_for(w)
    tail = " 뜨끈한 국물 있는 집에 점수 더 줬어유." if wx["kind"] == "warm" else \
        " 시원한 메뉴 있는 집에 점수 더 줬어유." if wx["kind"] == "cool" else ""
    gate = "그 시간에" if w["min"] is not None else "그날"
    past = f"{w['past']}은 벌써 지나서 " if w.get("past") else ""
    return f"{past}{w['label']} 기준으로 {gate} 문 닫는 집은 뺐어유. {wx['text']}{tail}", wx["kind"]


QUESTIONS = {
    "area": "어느 동네로 가셔유? 둔산, 유성, 대전역처럼 동네 이름만 말해도 돼유.",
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
    if not state["from"] and not any(state["area"].get(k) for k in ("spot", "near", "dongs", "dong", "district")):
        order.append("area")  # 지역을 말하지 않으면 가장 먼저 묻는다 (기획서 5-4)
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
        # 골라도 후보가 하나도 안 줄어드는 질문은 묻지 않는다 (예: 7곳 다 혼자 가도 되는 집)
        if opts and all(o.get("count", 0) >= len(cands) for o in opts):
            continue
        if len(opts) >= 2 or (kind in ("area", "walk", "years", "when") and opts):
            return kind, opts
    return None, []


# ── 내 취향·인기 점수 (마이페이지 취향 설정·찜·별점) ─────────────────────────────

def _bonus(row, state=None):
    """걷는 시간에서 빼 줄 '분'. 취향 태그 겹침 최대 6분, 자주 가는 동네 2분,
    인기(찜 수·평균 별점)는 우선순위에서 '찜 수'를 앞에 둘수록 크게 본다."""
    me = _ME.get()
    hit = [t for t in row["tag_names"] if t in me["tags"]]
    b = min(len(hit), 3) * 2
    st = state
    if st:
        # 같이 가는 사람에 맞는 가게 분위기 (기획서 5-2 ③). 데이터에 '조용함'이 없어 태그로 대신한다
        good = WITH_FIT.get(st["with"], ()) + (("골목안", "2층숨은집") if "주점" in st["exclude_categories"] else ())
        b += 3 * min(sum(t in row["tag_names"] for t in good), 2) + (2 if any(t in me["areas"] for t in row["tag_names"]) else 0)
    wx = _WX.get()
    if wx == "warm" and "뜨끈한국물" in row["tag_names"] and not _cold(row):
        b += 4
    elif wx == "cool" and _cold(row):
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
        # 가장 가까운 집에서 5분 안쪽이면 내 취향·인기가 높은 집을 먼저. "가까운 데"라고 했으면 정말 가장 가까운 집
        if not pool:
            return None
        nearest = min(near(r) for r in pool)
        # 동네·출발지를 안 정했으면 거리는 아무 기준점에서 잰 것이라, 폭을 넓혀 누구랑·취향을 더 본다
        window = 0 if "distance" in state["prefs"] else 5 if state["from"] or any(state["area"].values()) else 15
        close = [r for r in pool if near(r) <= nearest + window]
        return min(close, key=lambda r: (-_bonus(r, state), near(r), r["id"]))
    elif key == "price":
        chosen = [r for r in pool if r["is_good_price"]]
    elif key == "hygiene":
        chosen = [r for r in pool if r["is_model_restaurant"] or r["is_food_safe"]]
    elif key == "menu":
        chosen = [r for r in pool if state["menus"] and r["menu_keyword"] in state["menus"]]
    elif key == "years":
        return min(pool, key=lambda r: (r["license_date"], r["id"])) if pool else None
    elif key == "any":
        return min(pool, key=lambda r: (-_bonus(r, state), r["license_date"], r["id"])) if pool else None
    else:
        chosen = []
    return min(chosen, key=lambda r: (near(r) - _bonus(r, state), r["id"])) if chosen else None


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
    return f"{row['dong'] or row['district']} 노포 · 인허가 기준 {years}년"


def _item(state, row, criterion, reason, widened=None):
    minutes, name, kind = _walk(state, row)
    dish = _dish(state, row)
    if kind == "landmark" and minutes is not None and minutes > 30:
        minutes = None  # 손님이 말하지 않은 기준점에서 먼 거리("대전역에서 104분")는 보여 줘도 쓸모없다
    return {
        "criterion": {"key": criterion, "label": CRITERIA[criterion]} if criterion else None,
        "nopo": to_public(row),
        "reason": reason,
        "distance_m": minutes * WALK_M_PER_MIN if minutes is not None else None,
        "walk_min": minutes,
        "dish": dish,  # 대표 메뉴는 아니지만 메뉴판에 있어서 고른 음식
        "distance_from": {"name": name, "kind": kind},
        "widened": widened,
    }


def pick_three(state, tiers):
    """tiers = [(넓힌 조건 이름 또는 None, 후보 목록), ...]. 딱 맞는 후보부터 기준별로 한 곳씩 고른다."""
    order = [k for k in state["prefs"] if k in CRITERIA]
    order += [k for k in _ME.get()["priority"] if k in ("distance", "price") and k not in order]
    order += [k for k in ("distance", "price", "hygiene") if k not in order]
    order += [k for k in ("years", "menu") if k not in order]
    # 출발지를 모르면 "가장 가까운 집"은 아무 기준점(대전역 등)에서 잰 것이라 거짓말이 된다. 거리로는 고르지 않는다
    based = state["from"] or any(_walk(state, r)[2] == "said" for _, pool in tiers for r in pool[:1])
    order = [k for k in order if (based or k != "distance") and not (k == "price" and state["no_price"])]
    items, used, used_keys = [], set(), []
    # 걸어서 15분(손님이 더 말했으면 그 시간)이 넘는 집은 "가까운 집"으로 고르지 않고, 3곳을 채우는 데도 쓰지 않는다
    limit = max(NEAR_RADIUS, state["walk_said"] or 0)
    fits = lambda r: not based or (_walk(state, r)[0] or 0) <= limit
    picked = []
    for widened, pool in tiers:
        pool = [r for r in pool if r["id"] not in used]
        main = [k for k in order if k not in used_keys]
        for i, key in enumerate(main + (["distance", "years"] if based else ["any"]) * 3):
            if len(items) >= 3 or not pool:
                break
            row = _pick_one(key, pool if i < len(main) else [r for r in pool if fits(r)], state)
            if row is None or key == "distance" and not fits(row) and (key not in state["prefs"] or items):
                continue
            better = any(r["license_date"] < row["license_date"] if key == "years"
                         else (_walk(state, r)[0] or 0) < (_walk(state, row)[0] or 0) for r in picked)
            left = "남은 " if better or state["rejected_ids"] else ""
            dongs = _dong_names(state)
            if key == "years" and dongs and not state["area"].get("spot") and sum(len(rest) for _, rest in tiers) > 1:  # 옆 동까지 보니 어디서 가장 오래됐는지 밝힌다
                left = f"{row['dong'] if row['dong'] in dongs and len(dongs) == 1 else '그 동네' if row['dong'] in dongs else '옆 동네'} {left}"
            reason = _reason(key, row, left)
            if key == "distance" and any((_walk(state, r)[0] or 0) < (_walk(state, row)[0] or 0) for _, rest in tiers for r in rest if r["id"] not in used):
                reason = f"{left}가까운 집 중 내 취향에 맞는 집" if any(t in _ME.get()["tags"] for t in row["tag_names"]) else f"{left}가까운 편인 집"  # 로그인 안 한 손님의 취향은 모른다
            note = _personal_note(row)
            items.append(_item(state, row, None if key == "any" else key, f"{reason} · {note}" if note else reason, widened))
            picked.append(row)
            used.add(row["id"])
            used_keys.append(key)
            pool = [r for r in pool if r["id"] != row["id"]]
        if len(items) >= 3:
            break
    # 20분 넘게 걸어도 된다는 손님에게 "걷기 귀찮다면"부터 보여 주지 않는다. "가까운 데"·"좀 멀다"라고 했으면 그대로 맨 앞
    if (state["max_walk_min"] or 0) >= LONG_WALK and "distance" not in state["prefs"]:
        items.sort(key=lambda it: (it["widened"] is not None, it["dish"] is not None, (it["criterion"] or {}).get("key") == "distance"))
    # 걸어서 15분이 넘거나, 다른 기준으로 고른 집이 더 가까우면 "걷기 귀찮다면"을 붙이지 않는다
    walks = [it["walk_min"] for it in items if it["walk_min"] is not None]
    for it in items:
        if (it["criterion"] or {}).get("key") == "distance" and (it["walk_min"] is None or it["walk_min"] > min(walks + [NEAR_RADIUS])):
            it["criterion"] = None
    return items


# 기획서 5-4: 분위기 → 거리 순으로 넓힌다. 그래도 모자라면 음식, 마지막에 대전 전체.
WIDEN_STEPS = [("mood", "분위기"), ("distance", "거리"), ("food", "음식"), ("region", "지역")]


def _none_note(state, rows, items, food_done=False):
    """딱 맞는 집이 하나도 없을 때: 무엇 때문에 없는지와 대신 어디서 골랐는지를 그대로 말한다."""
    where = _where({**state, "from": None})
    if state["from"] and where == "대전":
        where = f"{state['from']['name']}에서 걸어서 {state['max_walk_min'] or DEFAULT_RADIUS}분 안"
    elif not state["from"] and state["walk_said"] and (state["area"].get("spot") or {}).get("exact") and state["area"].get("alias"):
        where = f"{state['area']['alias']}에서 걸어서 {state['walk_said']}분 안"
    here = [r for r in rows if not _excluded(state, r) and _area_ok(state, r)]
    food = [r for r in here if _food_ok(state, r)]
    what = "·".join(dict.fromkeys(w for v in state["menus"] + state["categories"] or state["tags"] for w in v.split("·")))
    when = "그때" if state["when"] else "지금"
    if food_done:
        why = f"{where + '엔 ' if food else ''}{when} 문 연 {what + ' ' if what else ''}노포는 {'더 없어유' if food else '다 보여 드렸어유'}."
    elif not here:
        why = f"{where.replace(' 근처', ' 바로 옆')}엔 노포가 없어유."  # "충남대 근처엔 없어유" 하고 걸어서 10분 집을 보여 주면 앞뒤가 안 맞는다
    elif not food and any(_food_ok(state, r) and _area_ok(state, r) for r in rows):
        why = f"{where}엔 말씀하신 조건에 맞는 {what} 노포가 없어유."
    elif not food:
        why = f"{where}엔 {what} 노포가 없어유."
    elif all(_closed_at(r, state["when"] or _now_when()) for r in food):
        why = f"{where}에 {what + ' ' if what else ''}노포가 {len(food)}곳 있는데 {when} 문 연 데가 없어유."
    elif state["moods"] and all(it["widened"] == "분위기" for it in items):
        return f"{where}에 {'·'.join(state['moods'])} 조건까지 맞는 노포는 없어유. 대신 그 근처 다른 집으로 골라 봤어유. {OTHER_AREA}"
    else:
        why = f"{where}엔 말씀하신 조건에 딱 맞는 노포가 없어유."
    by = {label: "·".join(it["nopo"]["name"] for it in items if (it.get("criterion") or {}).get("label") == label) for label in ("음식이 중요하다면", "거리가 중요하다면")}
    nearby = "·".join(it["nopo"]["name"] for it in items if (it.get("criterion") or {}).get("label") == NEARBY)
    if nearby:
        return f"{why} 대신 가까운 {nearby} 어때유? {OTHER_AREA}"
    if any(by.values()):
        return " ".join([why, *(f"{label} {names}" + (" 어때유?" if label[0] == "거" or not by["거리가 중요하다면"] else ",") for label, names in by.items() if names)])
    dongs = "·".join(dict.fromkeys(it["nopo"]["dong"] for it in items if it["nopo"]["dong"]))
    how = "다른 음식까지 넓혀 " if any("음식" in (it["widened"] or "") for it in items) else ""
    return f"{why} 대신 {dongs}에서 {how}골라 봤어유. {OTHER_AREA}"


def _far_from(state, rows):
    """집까지 걷는 시간을 재는 함수. 동네 이름만 말했으면 그 동네 노포들의 한가운데에서 잰다. 동네도 없으면 None."""
    if based_walk(state):
        return lambda r: _walk(state, r)[0] if _walk(state, r)[0] is not None else 9999
    dongs = _dong_names(state)
    here = [r for r in rows if r["dong"] in dongs and r.get("lat") and r.get("lng")]
    if not here:
        return None
    lat, lng = (sum(r[k] for r in here) / len(here) for k in ("lat", "lng"))
    return lambda r: _walk_from(lat, lng, r) if r.get("lat") else 9999


def _food_or_near(state, rows, rejected, after_another):
    """말한 곳에 그 음식이 없을 때: [같은 음식을 하는 가장 가까운 집들, 근처의 다른 음식 집들]. 둘 다 있어야 견줄 수 있어 하나라도 없으면 None.
    "다른 데"로 한쪽을 다 넘겼으면 남은 쪽만이라도 보여 준다."""
    def find(*relax):
        return [r for r in candidates(state, rows, relax) if r["id"] not in rejected]

    if find("mood"):
        return None  # 분위기만 빼면 그곳에 있다
    food = find("mood", "distance", "region")  # 대전 전체에서 찾고 아래에서 가까운 순으로 세운다
    near = [r for r in find("mood", "food") or find("mood", "food", "distance") if not _food_ok(state, r)]
    if not (food and near) and not (after_another and (food or near)):
        return None
    if not (state["from"] or state["area"].get("spot")):
        # 동네 이름만 말했으면 그 동네 노포들의 한가운데에서 잰다
        here = [r for r in rows if _area_ok(state, r) and r.get("lat") and r.get("lng")] or near
        lat, lng = (sum(r[k] for r in here) / len(here) for k in ("lat", "lng"))
        far = lambda r: _walk_from(lat, lng, r)
        near = [r for r in near if _area_ok(state, r) or r.get("lat") and far(r) <= 15]  # 둔산동이라는데 먼 도마동을 "거리가 중요하다면"에 넣지 않는다
        food.sort(key=lambda r: (2 if far(r) > SPECIALTY_WALK else 0 if _main_food(state, r) else 1, far(r)))
        near.sort(key=lambda r: (-_bonus(r, state), _walk_from(lat, lng, r)))
    else:
        for pool in (food, near):
            pool.sort(key=lambda r: (_food_rank(state, r), _walk(state, r)[0] if _walk(state, r)[0] is not None else 9999))
        far = lambda r: _walk(state, r)[0] if _walk(state, r)[0] is not None else 9999
        near = [r for r in near if far(r) <= DEFAULT_RADIUS]
    if state["side"] == "menu":
        return food, near  # 손님이 "음식이 더 중요해"라고 골랐으면 멀어도 보여 준다
    # 걸어서 30분이 넘으면 근처에 없는 것이다. 신탄진에서 매운탕을 찾는데 138분 걸리는 집을 내밀지 않는다
    food = [r for r in food if far(r) <= DEFAULT_RADIUS]
    return (food, near) if food or near else None


NEARBY = "대신 가까운 집"


def _split_items(state, food, near):
    """음식 2곳 + 거리 1곳. 보여 준 뒤에 "거리가 중요해"처럼 하나를 고르면 그쪽만 3곳."""
    side = "menu" if not near else "distance" if not food else state["side"]
    n_food, n_near = {"menu": (3, 0), "distance": (0, 3)}.get(side, (2, 1))
    items = []
    for rows, key, label, widened in ((food[:n_food], "menu", "음식이 중요하다면", "거리"), (near[:n_near], "distance", "거리가 중요하다면", "음식")):
        for r in rows:
            what = r["menu_keyword"] or r["category"]
            it = _item(state, r, key, f"{r['dong'] or r['district']}의 {what} 노포 · 인허가 기준 {date.today().year - r['license_date'].year}년", widened)
            it["criterion"]["label"] = label if food or state["side"] else NEARBY  # 견줄 음식 집이 없으면 "거리가 중요하다면"이 안 맞는다
            items.append(it)
    return items


def recommend(state, rows, message, after_another=False):
    """기준별로 3곳까지 추천. 딱 맞는 곳이 1~2곳이면 그만큼만, 하나도 없을 때만 분위기 → 거리 → 음식 순으로 넓혀 찾는다 (기획서 5-4).
    after_another: "다른 데 보여 줘"로 불렸는가. 딱 맞는 곳을 다 넘겼으면 넓히지 않고 기준을 묻는다."""
    # 싫다고 한 집(rejected)은 다시 안 보여 준다. "다른 데"로 넘긴 집(shown)은 이번 추천에서만 뺀다
    rejected = set(state["rejected_ids"]) | (set(state["shown_ids"]) if after_another else set())
    exact = [r for r in candidates(state, rows) if r["id"] not in rejected]
    steps = WIDEN_STEPS
    split = None
    # 싫다고 한 집만 남았을 때도 없는 것으로 본다. 그래야 같은 음식을 조금 더 멀리서라도 찾아 준다
    disliked_all = bool(candidates(state, rows)) and all(r["id"] in state["rejected_ids"] for r in candidates(state, rows))
    if (disliked_all or not candidates(state, rows)) and (state["menus"] or state["categories"] or state["tags"]) and (state["from"] or any(state["area"].values())):
        split = _food_or_near(state, rows, rejected, after_another)
    if split:
        pass  # "다른 데"를 눌러도 두 갈래로 다음 집을 보여 준다
    elif after_another and len(state["shown_ids"]) >= 3:  # 1~2곳만 보여 줬으면 음식·지역까지 넓혀서라도 더 찾아 준다
        # "다른 데"를 누르면 다른 음식이나 대전 전체로는 넓히지 않는다. 다 넘겼으면 기준을 묻는다
        steps = [s for s in WIDEN_STEPS if s[0] not in ("food", "region")]
        wide = candidates(state, rows, relax=tuple(s for s, _ in steps))
        if not any(r["id"] not in rejected for r in wide):
            return priority_question(state)
    elif not after_another and not exact and candidates(state, rows):
        # 추천한 집을 다 넘김 → "뭐가 제일 중요해유?" (무작위로 끝없이 돌리지 않는다)
        return priority_question(state)

    when_note = None
    if state["when"]:
        when_note, kind = _when_note(state)
        _WX.set(kind)
        if state["when_said"]:
            when_note = None  # 같은 날짜로 다시 추천할 땐 또 말하지 않는다
        state["when_said"] = True
    dongs = _dong_names(state)
    # 동네 이름만 말했으면 그 동 집부터, 그다음 바로 옆 동. 건물까지 말했으면 거기서 가까운 순이라 나누지 않는다
    out = lambda r: bool(dongs) and r["dong"] not in dongs
    late = lambda r: out(r) and not state["area"].get("spot")
    tiers = [(None, [r for r in exact if (_food_rank(state, r), late(r)) == (k, o)]) for k in (0, 1, 2) for o in (False, True)]
    relax, labels = [], []
    if not exact and not split:
        for step, label in steps:
            relax.append(step)
            labels.append(label)
            more = [r for r in candidates(state, rows, relax=tuple(relax)) if r["id"] not in rejected]
            far_from = _far_from(state, rows)
            if more and far_from and not state["from"]:
                # "서구청 근처"를 넓혀도 멀리(걸어서 89분)까지 섞지 않는다. 30분 안, 없으면 제일 가까운 집에서 10분 더까지
                # 음식을 정했으면 30분 넘는 집은 근처에 없는 것이다. 카이스트에서 칼국수를 넓혀 달라는데 44분 집을 내밀지 않는다
                food = (state["menus"] or state["categories"]) and state["side"] != "menu" and "food" not in relax  # 음식까지 넓혔는데도 다 멀면(장동) 제일 가까운 집
                far = DEFAULT_RADIUS if food else max(DEFAULT_RADIUS, min(map(far_from, more)) + 10)
                more = [r for r in more if far_from(r) <= far]
            tiers.append((label, more))
            if more:
                break  # 조금만 넓혀도 나오면 거기서 멈춘다. 수를 채우려고 다른 음식까지 섞지 않는다
    items = _split_items(state, *split) if split else pick_three(state, tiers)
    if len(exact) == 1:
        items[0]["reason"] = items[0]["reason"].replace("남은 ", "").replace("후보 중 가장 가까운 집", "조건에 딱 맞는 집").replace("후보 중 가장 오래된 집", "조건에 딱 맞는 집")  # 견줄 집이 없다
    if not items:
        done = "이 근처 노포는 여기까지 다 보여 드렸어유." if after_another or state["shown_ids"] else "말씀하신 조건에 맞는 노포는 못 찾았어유."
        return _reply(state, f"{done} 조건을 바꿔 말하거나 지도에서 찾아 봐유", [])

    used_labels = [lb for lb in labels if any(it["widened"] == lb for it in items)]
    note = None
    if used_labels:
        joined = "·".join(used_labels)
        seen_all = after_another and candidates(state, rows)
        note = f"딱 맞는 곳은 {'다 보여 드려서' if seen_all else '없어서'} {joined} 조건을 넓혀 찾았어유."
    ids = [it["nopo"]["id"] for it in items]
    before = state["last_ids"]
    _add(state["shown_ids"], ids)
    state["last_ids"] = ids
    state["phase"] = "result"
    state["pending"] = None
    res = {"type": "result", "message": message, "widened_note": note, "when_note": when_note, "items": items,
           "state": state, "examples": AFTER_EXAMPLES}
    if not any(r["id"] not in state["rejected_ids"] for r in candidates(state, rows)):
        res["_none"] = _none_note(state, rows, items, food_done=disliked_all or bool(split) and after_another and not split[0] and any(r["id"] in rejected and _food_ok(state, r) for r in rows))
    if before and set(before) == set(ids) and not (res.get("_none") and not split and "분 안엔" in res["_none"]):  # 같은 집을 다시 보여 주면서 "다시 골랐어유"라고 하지 않는다
        res["_none"] = ("말씀하신 조건을 넣어도 같은 집이 나와유. 다른 집을 보려면 '더 추천받기'를 눌러 봐유." if before == ids
                        else "조건에 맞는 집은 그대로라서 순서만 바꿔 놨어유. 첫 번째가 말씀하신 기준에 제일 가까워유.")
    elif exact and len(items) < 3:
        res["_few"] = (f"나머지는 좀 걸어야 해서 {len(items)}곳만 골랐어유. 더 걸어도 괜찮으면 '더 추천받기'를 눌러 봐유." if len(exact) > len(items)
                       else f"조건에 딱 맞는 데는 {'이제 ' if after_another else ''}{len(items)}곳이에유. 더 보고 싶으면 '더 추천받기'를 눌러 봐유.")
    if any(it["dish"] for it in items) and not split and not (state["menus"] and set(state["menus"]) <= set(DISHES)):
        what = "·".join(dict.fromkeys(w for v in state["menus"] + state["categories"] or state["tags"] for w in v.split("·")))
        near = f"걸어서 {max(SPECIALTY_WALK, state['max_walk_min'] or 0)}분 안에는 " if based_walk(state) else ""
        res["_few"] = f"{near}{what} 전문인 집이 모자라유. 대신 여기도 팔아유."
    beside = "·".join(dict.fromkeys(it["nopo"]["dong"] for it in items if it["nopo"]["dong"] and it["widened"] is None and out(it["nopo"])))
    if beside:
        res["_few"] = " ".join(filter(None, [res.get("_few"), f"바로 옆 {beside}까지 같이 봤어유."]))
    return res


def priority_question(state):
    state["phase"] = "priority"
    state["pending"] = None
    state["priority"] = None  # 다시 묻는 것이라 앞에서 고른 기준은 잊는다
    return {"type": "priority",
            "message": "뭐가 제일 중요해유? 거리, 가격, 위생, 메뉴, 업력, 분위기 중에 골라 줘유.",
            "options": [{"id": i, "label": lb} for i, lb in PRIORITY_OPTIONS],
            "state": state, "examples": []}


def ranked(state, rows, key):
    """고른 기준으로 줄 세운 목록 (기획서 5-1 추천 후). 기준이 둘 이상이면 key 는 "menu+mood". 싫다고 한 곳도 다시 줄에 넣지 않는다."""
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

    keys = key.split("+")
    filters = [k for k in keys if k not in ("distance", "years")]
    if filters:
        pool = [r for r in pool if _meets(state, r, filters)]
    # 순서를 정하는 기준이 둘 이상이면 기준마다 매긴 순위를 더한다 ("거리랑 업력" → 둘 다 앞쪽인 집부터)
    orders = {
        "distance": near,
        "years": lambda r: (r["license_date"], r["id"]),
        "mood": lambda r: (-len(_mood_tags(r)), r["license_date"], r["id"]),
    }
    score = {r["id"]: 0 for r in pool}
    for by in [orders[k] for k in keys if k in orders] or [near]:
        for i, r in enumerate(sorted(pool, key=by)):
            score[r["id"]] += i
    # 고른 기준에 다 맞는 집이 먼저, 하나만 맞는 집은 뒤
    return sorted(pool, key=lambda r: (-len(_meets(state, r, filters)), score[r["id"]], near(r)))


def _meets(state, row, keys):
    """고른 기준 중 이 집이 맞는 것. 거리·업력은 어느 집에나 있어 순서에만 쓴다."""
    ok = {
        "price": row["is_good_price"],
        "hygiene": row["is_model_restaurant"] or row["is_food_safe"],
        # 말한 메뉴가 있으면 그 메뉴 집만, 없으면 대표 메뉴가 알려진 집만
        "menu": row["menu_keyword"] in state["menus"] or _dish(state, row) if state["menus"] else row["menu_keyword"],
        "mood": _mood_tags(row),
    }
    return [k for k in keys if ok[k]]


def _said_priorities(message):
    """"메뉴랑 분위기요" → ["menu", "mood"]. 말한 순서대로, 빼 달라거나 상관없다고 한 것은 뺀다."""
    found = []
    for pattern, key in PRIORITY_WORDS:
        m = re.search(pattern, message)
        if m and not _negated(message, m.start(), m.end()) and not _has(r"^\S{0,3}\s*(상관|안\s*중요)", message[m.end():]):
            found.append((m.start(), key))
    return [k for _, k in sorted(found)]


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
    if not start and (state["menus"] or state["categories"]) and not any(_food_ok(state, r) for r in page):
        message = "말씀하신 음식은 이 근처에 더 없어서, 다른 음식까지 넣어 줄 세워 봤어유."
    items = []
    keys = key.split("+")
    names = {i[3:]: lb for i, lb in PRIORITY_OPTIONS}
    filters = [k for k in keys if k not in ("distance", "years")]
    title = RANK_LABELS[key] if len(keys) == 1 else "·".join(names[k] for k in keys) + " 순"
    for i, row in enumerate(page):
        rank = start + i + 1
        reason = f"{title} {rank}위 ({len(order)}곳 중)"
        missing = [names[k] for k in filters if k not in _meets(state, row, filters)]
        if missing:
            reason += f" · {'·'.join(missing)} 기준에는 안 맞아유"
        if "mood" in keys and _mood_tags(row):
            reason += " · " + " ".join("#" + t for t in _mood_tags(row))
        items.append(_item(state, row, None, reason))
    state["priority_offset"] = start + len(page)
    ids = [it["nopo"]["id"] for it in items]
    _add(state["shown_ids"], ids)
    state["last_ids"] = ids
    return {"type": "result", "message": message, "widened_note": None, "items": items,
            "state": state, "examples": ["다른 데 보여 줘"]}


# ── 응답 ────────────────────────────────────────────────────────────────────

def _walk_from(lat, lng, row):
    """직선거리 × 1.3(골목 돌아감) ÷ 분당 80m 로 어림한 걷는 분."""
    dy = (row["lat"] - lat) * 111000
    dx = (row["lng"] - lng) * 111000 * math.cos(math.radians(lat))
    return round(math.hypot(dx, dy) * 1.3 / WALK_M_PER_MIN)


_GEO = {}


def _geocode(name):
    """카카오 키워드 장소 검색 → {name, lat, lng, dong, daejeon}. 못 찾거나 키가 없으면 None."""
    if name in _GEO:
        return _GEO[name]
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        return None
    url = ("https://dapi.kakao.com/v2/local/search/keyword.json?size=1&x=127.38&y=36.35&sort=accuracy&query="
           + urllib.parse.quote(name))
    if name in CITY_DONGS:  # 장소 검색은 '도안동'에 엉뚱한 가게를 준다. 동은 주소로 찾는다
        url = "https://dapi.kakao.com/v2/local/search/address.json?size=1&query=" + urllib.parse.quote("대전 " + name)
    try:
        req = urllib.request.Request(url, headers={"Authorization": f"KakaoAK {key}"})
        with urllib.request.urlopen(req, timeout=3) as res:
            docs = json.load(res)["documents"]
    except Exception:
        return None
    hit = None
    if docs:
        d = docs[0]
        words = d["address_name"].split()  # "대전 서구 둔산동 1036"
        hit = {"name": d.get("place_name") or name, "lat": float(d["y"]), "lng": float(d["x"]),
               "dong": next((w for w in words if w.endswith(("동", "가"))), None), "daejeon": words[0].startswith("대전")}
    _GEO[name] = hit
    return hit


def _nearby_area(name, rows):
    """노포가 없는 동 → 거기서 가장 가까운 노포가 있는 동 (이름, 동 목록, 구 목록). 위치를 못 찾으면 None."""
    g = _geocode(name if name.endswith("동") else name + "동")
    if not g or not g["daejeon"]:
        return None
    row = min((r for r in rows if r.get("lat") and r["dong"]), key=lambda r: _walk_from(g["lat"], g["lng"], r))
    return row["dong"], [row["dong"]], [row["district"]]


def _spot_name(message):
    """규칙으로 장소 이름 뽑기 (AI 를 못 쓸 때): 'KT인재개발원에서', '갤러리아 근처'."""
    m = re.search(r"([가-힣A-Za-z0-9]{2,}?)\s*(?:에서|" + NEAR + ")", message)
    return m.group(1) if m else None


def _course_start(state, message):
    """코스를 보던 손님이 말한 출발지 → 좌표. 추천 조건(state)은 건드리지 않는다: 코스만 다시 짠다."""
    m = re.search(r"^(.*?)\s*(?:에서|부터|출발)", message)
    name = m.group(1) if m else ""
    if not name:  # "출발은 시청역이야"
        m = re.search(r"출발\S*\s+(.+?)(?:이야|이에요|예요|이에유|이유|이요|요|야|로|으로)?[.!~]*$", message)
        name = m.group(1) if m else ""
    name = re.sub(r"^(?:(?:난|나는|나|저는|저|전|우린|우리는|우리|저희는|아니|근데|그럼|그러면|지금|이제|오늘|내일|그냥|바로)\s+)+", "", name.strip() + " ").strip()[:40]
    if not name or re.fullmatch(r"(우리|내|저희)?\s*(집|회사|학교|숙소|호텔|여기|거기|저기|지금|바로)", name):
        return _reply(state, "어디서 출발하셔유? 역이나 건물 이름으로 말해 주면 거기서부터 코스를 다시 짜 볼게유.", [])
    for pattern, key in PLACE_WORDS:
        if re.fullmatch(rf"(?:한화생명\s*)?(?:{pattern})(?:\s*본점)?", name):
            return {"type": "start", "message": "", "state": state, "examples": [],
                    "start": {"key": key, "name": LANDMARKS[key]["name"]}}
    g = _geocode(name)
    if not g:
        return _reply(state, f"'{name}'이 어딘지 지도에서 못 찾았어유. 근처 역이나 큰 건물 이름으로 말해 줘유.", [])
    if not g["daejeon"]:
        return _reply(state, f"{g['name']}은 대전 밖이라 코스에 못 넣어유. 대전에서 출발할 곳을 말해 줘유.", [])
    return {"type": "start", "message": "", "state": state, "examples": [],
            "start": {"name": name, "lat": g["lat"], "lng": g["lng"]}}


def _unknown_place(state, p, message, rows):
    """기준점(대전역·성심당·볼파크)이 아닌 곳을 말했을 때 못 들은 척하지 않는다.
    찾으면 (안내 문장, 대신 찾을 동네), 못 찾으면 (안내 문장, None), 장소 말이 없으면 None."""
    name = p.get("spot") or (None if p.get("by_ai") else _spot_name(message))
    guessed = False
    # '갤러리아', '내일 점심 갤러리아'처럼 이름만 말했을 때: 날짜·시간 말을 빼고, 다른 걸 못 알아들었으면 장소 이름으로 본다
    rest = " ".join(w for w in message.split()
                    if not re.fullmatch(r"(지금|당장|오늘|내일|모레|이번|다음|주말|아침|점심|저녁|밤|낮|오전|오후|\S*요일|\d+시\S*|\d+일|\d+월\S*)(에|은|는)?", w))
    if (not name and not _understood({**p, "when": None}) and 1 < len(rest) <= 15 and _has(r"[가-힣A-Za-z0-9]{2}", rest)
            and state["phase"] == "asking" and state["pending"] in (None, "first", "area")
            and not _has(r"아무|상관|몰라|글쎄|추천|노포|뭐|먹(?:지|을|고|자|으)|배고|어디|^(네|응|어|아니)", rest)):
        name = re.sub(r"\s*(에서|근처|쪽|으로|로|요|유|이요)$", "", rest)
        guessed = True
    if not name:
        return None
    if re.fullmatch(r"(우리|내|저희)?\s*(집|회사|학교|숙소|호텔|여기|거기|저기)", name):
        return "거기가 대전 어디쯤이에유? 동네 이름이나 근처 건물 이름을 말해 주면 거기서 찾아 볼게유.", None
    g = _geocode(name)
    # 짐작한 이름은 지도 결과 이름에 그대로 들어 있을 때만 장소로 본다 ('hi' → 하이플러스오피스텔 같은 엉뚱한 검색 막기)
    if guessed and (not g or name.replace(" ", "").lower() not in g["name"].replace(" ", "").lower()):
        return None
    if not g:
        return (f"'{name}'이 어딘지 지도에서 못 찾았어유. "
                "동네 이름(은행동·둔산동)이나 대전역·성심당·볼파크로 말해 주면 거기서 찾아 볼게유."), None
    if not g["daejeon"]:
        return f"{g['name']}은 대전 밖이라 못 찾아 드려유. 대전 어디로 가실지 말해 봐유.", None
    near = sorted(((_walk_from(g["lat"], g["lng"], r), r) for r in rows if r.get("lat") and r.get("lng")), key=lambda x: x[0])
    spot = {"name": g["name"], "lat": g["lat"], "lng": g["lng"]}
    close = [r for m, r in near if m <= 15]
    if close:
        return f"{g['name']}에서 걸어서 15분 안으로 찾아 볼게유.", {**spot, "walk": 15}  # 몇 곳인지는 뒤 문장이 말한다
    if g["dong"] and any(r["dong"] == g["dong"] for r in rows):
        return f"{g['name']} 바로 근처(걸어서 15분)엔 노포가 없어유. 대신 같은 동네인 {g['dong']}에서 찾아 볼게유.", {**spot, "dong": g["dong"]}
    m, r = near[0]
    far = f"걸어서 {m}분쯤" if m <= DEFAULT_RADIUS else f"{m * 75 / 1000:.0f}km쯤"
    return f"{g['name']} 근처엔 노포가 없어유. 그나마 가까운 {r['dong']}({r['name']}, {far})에서 찾아 볼게유.", {**spot, "dong": r["dong"]}


def _reply(state, message, examples=None):
    return {"type": "reply", "message": message, "state": state,
            "examples": AFTER_EXAMPLES if examples is None else examples}


def _ask(state, mode, rows):
    """후보가 몇 곳 안 되거나 질문을 다 썼으면 추천, 아니면 다음 질문. 맘에 안 들면 '더 추천받기'로 다음 집을 본다."""
    cands = [r for r in candidates(state, rows) if r["id"] not in set(state["rejected_ids"])]
    if len(cands) <= 3 or state["question_count"] >= MAX_QUESTIONS:
        return recommend(state, rows, "찾아 놨어유.")
    kind, opts = _next_question(state, cands)
    if kind is None:
        return recommend(state, rows, "찾아 놨어유.")
    state["asked"].append(kind)
    state["question_count"] += 1
    state["pending"] = kind
    # 같은 수를 또 말하지 않고, 말로 할 때는 보기 대신 고를 거리를 질문에 붙인다 ("칼국수 3곳, 국밥 2곳")
    summary = _summary(state, cands)
    said, state["said_summary"] = state.get("said_summary"), summary
    hint = ", ".join(f"{o['label']} {o['count']}곳" for o in opts[:4] if 0 < o.get("count", 0) < len(cands)) if mode != "choice" else ""
    hint = hint if "," in hint and kind != "area" else ""  # 동네는 보기 몇 개를 붙이면 그중에서만 골라야 하는 줄 안다. 고를 거리가 하나뿐이면 오히려 헷갈려서 뺀다
    text = " ".join(x for x in (summary if summary != said else "", QUESTIONS[kind], f"({hint})" if hint else "") if x)
    resp = {"type": "question", "message": text,
            "state": state, "examples": [], "_options": opts, "left": len(cands)}  # left: 왜 더 묻는지 화면이 알려 줄 남은 집 수
    # 글로 쓰는 중에도 보낸다: 화면이 "고르기"로 바꾸면 방금 질문의 보기를 바로 보여 준다
    resp["options"] = opts + [{"id": "any", "label": "상관없음"}, {"id": "other", "label": "다른 동네 (직접 입력)" if kind == "area" else "그 외 (직접 입력)"}]
    return resp


def _apply_option(state, option_id):
    kind, _, value = option_id.partition(":")
    if kind == "near" and value in LANDMARKS:
        state["from"] = {"key": value, "name": LANDMARKS[value]["name"], "said": False}
        state["max_walk_min"] = NEAR_RADIUS
    elif kind == "alias":
        dongs, gus = next(((d, g) for n, d, g in ALIASES if n == value), ([], []))
        if dongs:
            state["area"] = {"district": None, "dong": None, "dongs": dongs, "alias": value, "districts": gus}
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
        state["max_walk_min"] = state["walk_said"] = int(value)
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
                # 멀다고 한 집보다 더 가까운 곳만 (같은 거리는 '더 가깝다'고 할 수 없다). 없으면 거리 제한은 그대로 둔다
                trial = dict(state, max_walk_min=min(walks) - 1)
                rejected = set(state["rejected_ids"])
                if any(r["id"] not in rejected for r in candidates(trial, rows)):
                    state["max_walk_min"] = min(walks) - 1
                else:
                    message = "그보다 가까운 데는 없어서, 그다음으로 가까운 데로 골랐어유."
    return message


def handle(req, user_id=None):
    """POST /api/chat 의 본체. req 는 dict (session_id, mode, message, option_id, state).
    user_id: 로그인했으면 마이페이지 취향·찜·별점을 추천 점수에 넣는다."""
    me = for_chat(user_id)
    _ME.set(me)
    _WX.set(None)
    _FORECAST.set(req.get("forecast") or {})
    # 내가 별점 2점 이하 준 집은 다시 추천하지 않는다
    rows = [r for r in all_confirmed() if r["id"] not in me["disliked"]]
    spots = {}
    for r in rows:
        if r.get("lat") and r["dong"]:
            spots.setdefault(r["dong"], []).append((r["lat"], r["lng"]))
    _SPOTS.set(spots)
    state = _load_state(req.get("state"))
    again = state["phase"] != "asking"
    resp, context = _decide(req, state, rows)
    if resp["type"] == "result":
        if not resp["state"]["first"]:
            resp["state"]["first"] = json.loads(json.dumps({k: resp["state"][k] for k in COND}))
        picks, ids = resp["state"]["picks"], [it["nopo"]["id"] for it in resp["items"]]
        if ids not in picks:
            resp["state"]["picks"] = (picks + [ids])[:1] + (picks + [ids])[1:][-9:]  # 처음 것과 최근 9번
    options = resp.pop("_options", None)  # 다음 질문일 때만 있다
    none = resp.pop("_none", None)  # 딱 맞는 집이 없다는 말. AI ② 가 "조금 넓혔어유"로 흐리지 못하게 이 말로 바꾼다
    few = resp.pop("_few", None)  # 3곳이 안 되는 까닭. 넓힌 것이 아니라서 AI ② 에게는 알리지 않고, 말한 뒤에 같은 자리에 보여 준다
    note = resp.pop("_note", None)  # 왜 그 동네에서 찾는지. AI ② 가 빼먹거나 바꾸지 못하게 말한 뒤에 앞에 붙인다
    # 다음 질문과 기준별 추천만 AI ② 가 말한다. 거절·안내·줄 세운 목록은 정해 둔 문장 그대로 쓴다
    # 동네를 묻는 말은 AI 가 보기 두 개만 골라 물어서("대전역이랑 성심당 중에") 정해 둔 문장을 쓴다
    fixed = resp.pop("_fixed", False)  # 가게 이름을 대고 물은 답은 사실 그대로 쓴다
    if (options and state["pending"] != "area") or (resp["type"] == "result" and state["phase"] == "result" and not fixed):
        speak(resp, options, context, again, rows, req.get("session_id"))
    for it in resp.get("items", []):  # 두부두루치기집을 왜 칼국수에 추천했는지. AI ② 가 빼먹거나 바꾸지 못하게 마지막에 붙인다
        if it.get("dish"):
            it["reason"] += f" · 여기도 {it['dish']} 팔아유"
    if none:
        resp["message"], resp["widened_note"] = none, None
    if few:
        resp["widened_note"] = few
    if note and not (none or "").startswith("말씀하신 조건을"):  # 같은 집이면 "다시 찾아 볼게유"가 안 맞는다
        resp["message"] = f"{note} {resp['message']}"
    tail = resp.pop("_tail", None)  # 추천하면서 같이 답할 말 (별점, 위생 인증)
    if resp["type"] == "result":
        by_id = {r["id"]: r for r in rows}
        unpriced = state["max_price"] and [it["nopo"]["name"] for it in resp["items"] if not _prices(by_id[it["nopo"]["id"]])]
        warn = [tail] * bool(tail) + [chat_answers.CAUTIONS[c] for c in state["cautions"] if c in chat_answers.CAUTIONS]
        _remove(state["cautions"], ["info"])  # 시설 이야기는 한 번만 알린다
        asked = state["when"]
        odd_hour = asked and asked["min"] is not None and (asked["min"] < 600 or asked["min"] >= 1260 or _has(r"(열|여|문)\S*\s*\?", req.get("message") or ""))
        unknown = odd_hour and [it["nopo"]["name"] for it in resp["items"] if not (by_id[it["nopo"]["id"]].get("naver_hours") or by_id[it["nopo"]["id"]].get("open_hours"))]
        if unknown:
            warn.append(f"{', '.join(unknown)}: 영업시간 정보가 없어서 그때 여는지는 몰라유. 전화해 보고 가유.")
        if unpriced:
            warn.append(f"{', '.join(unpriced)}: 가격 정보가 없어서 {state['max_price']:,}원 안인지는 몰라유.")
        if not fixed and not state["no_price"] and not state["max_price"] and _has(MONEY, req.get("message") or "") and not any(it["nopo"]["good_price"] for it in resp["items"]):
            warn.append("착한가격업소로 지정된 집이 없어서 싼 집이라고는 말씀 못 드려유. 가격은 카드의 '자세히'에서 볼 수 있어유.")
        resp["message"] = " ".join([resp["message"], *warn])
    return resp


# ── 동네 바꾸기 ──────────────────────────────────────────────────────────────
TOO_DEAR = r"비싸(?!도|지\s*않|면)|비싼데(?!\s*(로|도))|비싸네|더\s*(싼|저렴)|(가격|돈)\S{0,2}\s*부담"
MONEY = r"비싸|비싼|싼\s*(데|곳|집|거)|싸게|저렴|가성비|예산|\d\s*(만|천)?\s*원|[만천]\s*원"
RESTART = r"처음부터\s*(다시|새로|할|하)|(다시|새로)\s*시작|초기화|리셋"
NEXT_AREA = r"(옆|이웃|주변|근처)\s*(동네|동(?![가-힣]))|(동네|지역|범위)\S{0,2}\s*(좀\s*)?넓혀"
CHANGE_AREA = (r"(동네|지역|장소|위치)\S{0,2}\s*((좀|다시|다른\s*(데|곳)\S*)\s*)*(바꾸|바꿔|바꿀|바꼈|변경|옮기|옮길|다시\s*(고르|고를|골라|선택|정하|정할))"
               r"|(다른|딴)\s*(동네|지역)|(이|그)\s*(동네|지역)\S?\s*(말고|싫|별로|아니)|여기\S?\s*(말고|싫|별로)"
               r"|(다른|딴)\s*(데|곳)(으로|로)\s*(가|갈|바꾸|바꿔|바꿀|옮)")


def _no_negated(message):
    return re.sub(r"\S+\s*(?:말고|빼고|말구)\s*", "", message)  # "둔산 말고 갈마" → 갈마만 본다


def _wants_other_area(state, message):
    """지금 동네를 그만두겠다는 말인가. 아직 추천 전이고 동네를 정해 뒀으면 "다른 데 추천해줘"도 그 뜻이다."""
    if _has(CHANGE_AREA, message):
        return True
    placed = state["from"] or any(v for v in state["area"].values())
    return bool(state["phase"] == "asking" and placed and _has(r"(다른|딴)\s*(데|곳)", message))


def _names_area(message, rows):
    """바꿀 동네까지 말했나: '다른 동네 유성으로', '동네를 둔산 말고 갈마로 바꿔 줘'."""
    text = _no_negated(message)
    p = parse(text, rows)
    flat = text.replace(" ", "")
    return bool(p["place"] or p["districts"] or p["dongs"] or p["outside"] or _said_areas(text, rows, False)
                or any(n.replace(" ", "") in flat for n, _, _ in ALIASES) or any(_has(t[0], text) for t in NEAR_TAGS)
                or _spot_name(re.sub(CHANGE_AREA, " ", text)))


def _forget_area(state):
    """동네와 출발지만 잊는다. 음식이나 같이 가는 사람은 그대로 둔다."""
    state["area"], state["from"], state["max_walk_min"] = new_state()["area"], None, None
    state["asked"] = [k for k in state["asked"] if k not in ("area", "walk")]
    state["phase"], state["priority"], state["said_summary"] = "asking", None, None


def _ask_area(state, rows):
    state["pending"] = "area"
    state["asked"].append("area")
    opts = _options_area(state, candidates(state, rows))
    return {"type": "question", "message": f"그려유, 다른 동네로 찾아 볼게유. {QUESTIONS['area']}", "state": state, "examples": [],
            "_options": opts, "options": opts + [{"id": "any", "label": "상관없음"}, {"id": "other", "label": "다른 동네 (직접 입력)"}]}


def _drop_gone(state, message, rows):
    """빠진 사람 때문에 넣은 음식 조건을 거두고, 그 대목을 뺀 나머지 말을 돌려준다."""
    m = re.search(GONE, message)
    if not m:
        return message
    p, kinds = parse(m.group(), rows), chat_answers.cautions(m.group())
    foods = p["menus"] + p["ex_menus"] + p["categories"] + p["ex_categories"]
    if not foods and not kinds:
        return message
    for key in ("menus", "exclude_menus", "categories", "exclude_categories"):
        _remove(state[key], foods + (state["diet_out"] if kinds and key.startswith("exclude") else []))
    _remove(state["cautions"], kinds)
    if kinds:
        state["diet_out"] = []
    return (message[:m.start()] + " " + message[m.end():]).strip()


DROP = r"\S{0,2}\s*(?:조건|제한|기준|얘기)?\S?\s*(?:좀\s*)?(?:[빼뺴](?!지)|없애|지워|지우|취소|풀어|무시|필요\s*없)\S*(?:\s*(?:줘|주세요|봐\s*줘|돼|되|좋겠어)\S*)?"
DROPS = {"walk": r"거리|걷는\s*시간|\d+\s*분(?:\s*(?:안|이내))?", "years": r"업력|연차|오래된|\d+\s*년(?:\s*(?:넘은|이상))?", "price": r"가격|예산|착한\s*가격|[\d만천]+\s*원(?:\s*(?:이하|안))?",
         "mood": r"분위기", "when": r"시간|날짜|요일", "area": r"동네|지역|장소|위치", "with": r"부모님?|엄마|아빠|어머니|아버지|어른들?|가족|친구들?|애들?|아이들?|남편|아내|여자친구|남자친구|여친|남친|동료들?"}


def _drop_cond(state, message):
    """"거리 조건은 빼줘", "부모님은 빼고 나 혼자": 그 조건만 거두고 나머지 말을 돌려준다."""
    for key, word in DROPS.items():
        m = re.search(rf"(?<![가-힣\d])(?:{word}){DROP}", message)
        if not m:
            continue
        if key == "walk":
            state["max_walk_min"] = state["walk_said"] = None
        elif key == "years":
            state["min_years"] = None
        elif key == "price":
            state["max_price"] = state["no_price"] = None
        elif key == "mood":
            state["moods"], state["exclude_moods"] = [], []
        elif key == "when":
            state["when"], state["when_said"] = None, False
        elif key == "area":
            _forget_area(state)
        elif state["with"]:
            if state["with"] == "부모":
                _remove(state["exclude_categories"], ["주점", "고기"])
            _set_with(state, None)
        _remove(state["prefs"], [{"walk": "distance"}.get(key, key)])
        _add(state["asked"], [key])  # 빼 달라고 한 것은 다시 묻지 않는다
        if key == "area":
            state["asked"].remove("area")
        message = (message[:m.start()] + " " + message[m.end():]).strip()
    return message


def _edit_area(state, message, rows):
    """"은행동은 빼줘" / "선화동도 넣어줘": 정해 둔 동네에서 빼거나 더한 말로 바꿔 준다."""
    area = state["area"]
    now = [area["dong"]] if area.get("dong") else (area.get("alias") or "").split("·") if area.get("dongs") else []
    if not now or not now[0]:
        return message
    out = [n for n in now if re.search(rf"(?<![가-힣]){re.escape(n)}{NEGATION}", message)]
    rest = re.sub(rf"(?:{'|'.join(map(re.escape, out))}){NEGATION}\S*(?:\s*(?:줘|주세요)\S*)?", " ", message).strip() if out else message
    if out and not _names_area(rest, rows):
        left = [n for n in now if n not in out]
        if left:
            return f"{'이랑 '.join(left)}에서 {rest}"
        return f"다른 동네 {rest}"
    m = re.search(r"(?<![가-힣])([가-힣]{1,4}동)\s*도(?![가-힣])", message)
    if m and m.group(1) in {r["dong"] for r in rows} and m.group(1) not in now:
        return message[:m.start()] + f"{'이랑 '.join([*now, m.group(1)])}에서" + message[m.end():]
    return message


PICK_AGAIN = (r"(아까|처음|맨\s*첫|전에|방금|이전)(?!부터)(에|\s*번째)?\s*(전에\s*)?(처음\s*)?(에\s*)?"
              r"((추천|보여|골라|알려|말)\S{0,2}\s*(준|줬던|주신|한|했던|하신)|나온|나왔던|본|봤던|그)?\s*"
              r"(데|곳|집|가게|거기|거|것|식당|노포|추천)\S{0,2}\s*.{0,8}(다시|또|보여|뭐였|어디였|갈래|할래|할게|좋|나았|낫)")


def _pick_again(state, message, rows):
    """"아까 처음 추천한 데 다시 보여 줘": 새로 고르지 않고 그때 보여 준 집을 그대로 보여 준다. 그런 말이 아니면 None."""
    picks = state["picks"]
    if re.fullmatch(r"\s*(그냥\s*)?(아까|전에|이전|방금)\s*(꺼|거|것|집|데|곳)(로|으로|요|유)?[\s.!?~]*", message):
        message = "아까 추천한 데 다시 보여 줘"
    m = re.search(PICK_AGAIN, message)
    # "아까 추천한 데 근처로", "아까 추천한 데 국밥으로 다시"는 새로 골라 달라는 말이다
    if not picks or not m or _has(r"말고|빼고|제외|아닌|다른", message) or _has(r"근처|가까|비슷|처럼", m.group()) or _understood(parse(m.group(), rows)):
        return None
    other = parse(message[:m.start()] + " " + message[m.end():], rows)
    if _understood(other) and not _has(r"다시\s*(보여|알려|말해)", message[m.start():]):
        return None
    first = _has(r"처음|맨\s*첫", message)
    now = picks.index(state["last_ids"]) if state["last_ids"] in picks else len(picks)
    by_id = {r["id"]: r for r in rows}
    shops = [by_id[i] for i in picks[0 if first else max(now - 1, 0)] if i in by_id]
    if not shops:
        return None
    apply_parsed(state, other)  # "성심당 근처로 할게요. 아까 처음 추천한 데 다시 보여 줘": 조건은 다음 추천에 쓴다
    state["last_ids"], state["phase"], state["pending"] = [r["id"] for r in shops], "result", None
    return {"type": "result", "message": f"{'처음' if first else '아까'} 추천한 집이에유.", "widened_note": None,
            "items": [_item(state, r, None, f"{r['dong']} 노포 · 인허가 기준 {date.today().year - r['license_date'].year}년") for r in shops],
            "state": state, "examples": AFTER_EXAMPLES, "_fixed": True}


COND = ("from", "area", "menus", "categories", "exclude_categories", "exclude_menus", "tags", "exclude_tags", "moods", "exclude_moods",
        "with", "min_years", "max_walk_min", "walk_said", "prefs", "no_price", "max_price", "cautions", "diet_out", "side")
FIRST_AGAIN = r"(처음|맨\s*첨|원래)\S{0,2}\s*(에\s*)?(말한|말했던|얘기한|했던\s*말|조건|한\s*말)\s*(거|것)?\s*(대로|으로|로)|원래대로"
ONE = r"알아서\s*(좀\s*)?(해|골라|정해|추천)(?!.*다시)|(하나|한\s*(곳|군데|집))만\s*.{0,8}(골라|추천|찍|정해|꼽|알려|보여)|(네|니|너|달수)\S{0,2}\s*(골라|정해|찍어)|타협\S*\s*하나"
OPEN = r"(오늘|지금|내일|모레|주말|[월화수목금토일]요일)\s*(에|에도|도|은|는)?\s*(문\s*)?(열었|열어|여나|열려|여는|영업|해(?=\?|요\?)|하나(?=\?|요))\S*\s*$"


def _card(state, shop, text):
    """집 하나만 보여 준다."""
    state["last_ids"], state["focus"], state["phase"], state["pending"] = [shop["id"]], shop["id"], "result", None
    return {"type": "result", "message": text, "widened_note": None, "state": state, "examples": AFTER_EXAMPLES, "_fixed": True,
            "items": [_item(state, shop, None, f"{shop['dong']} 노포 · 인허가 기준 {date.today().year - shop['license_date'].year}년")]}


def _follow_up(state, message, rows, plain):
    """앞 대화를 봐야 알 수 있는 말. DB 와 state 로만 답한다. 그런 말이 아니면 None."""
    if _has(r"뭐라(고|\s)?\s*(말)?\s*했|(한|했던)\s*말.{0,6}기억|기억\s*(해|하|나)\S*\?", message):
        c = conditions(state)
        if c.get("같이 가는 사람"):
            c["같이 가는 사람"] = {"혼자": "혼자", "부모": "어른이랑", "여럿": "여럿이", "연인": "연인이랑"}.get(state["with"], f"{state['with']}랑")
        heard = ", ".join(("·".join(v) if isinstance(v, list) else v) + (" 빼고" if k.startswith("뺀") else "") for k, v in c.items())
        return _reply(state, f"지금까지 들은 건 이래유. {heard}. 바꿀 게 있으면 말해 줘유." if heard else "아직 들은 조건이 없어유. 동네나 먹고 싶은 걸 말해 줘유.")
    if state["first"] and _has(FIRST_AGAIN, message) and not _understood(plain):
        state.update(json.loads(json.dumps(state["first"])))
        by_id = {r["id"]: r for r in rows}
        shops = [by_id[i] for i in state["picks"][0] if i in by_id]
        if shops:
            res = _card(state, shops[0], "처음 말씀하신 조건으로 되돌렸어유. 그때 추천한 집이에유.")
            res["items"] = [_item(state, r, None, f"{r['dong']} 노포 · 인허가 기준 {date.today().year - r['license_date'].year}년") for r in shops]
            state["last_ids"], state["focus"] = [r["id"] for r in shops], None
            return res
    if _has(r"(어디|어느\s*(동네|동|구))\S{0,2}\s*노포\S{0,2}\s*(제일\s*|가장\s*)?많|노포\S{0,2}\s*(제일\s*|가장\s*)?많은\s*(데|곳|동네|동)", message):
        count = {}
        for r in rows:
            count[r["dong"]] = count.get(r["dong"], 0) + 1
        top = sorted((d for d in count if d), key=lambda d: -count[d])[:3]
        state["hint"] = top[0]
        return _reply(state, f"{', '.join(f'{d} {count[d]}곳' for d in top)} 순으로 많아유. 어디로 찾아 볼까유?", [f"{d}으로" for d in top])
    if plain["menus"] and not (plain["place"] or plain["dongs"] or plain["districts"]) and _has(r"(은|는|이|가|게)\s*(뭐야|뭐예요|뭔가요|뭐지|뭐여|뭐유)|무슨\s*음식|차이", message):
        return _reply(state, "음식 설명은 제가 자신이 없어유. 대신 그거 하는 노포는 찾아 드릴 수 있쥬. 어느 동네로 찾아 볼까유?", FIRST_EXAMPLES)
    by_id = {r["id"]: r for r in rows}
    shops = [by_id[i] for i in state["last_ids"] if i in by_id]
    if not shops:
        return None
    if _has(ONE, message) and not _understood({**plain, "prefs": []}) and not plain["another"]:
        best = max(shops, key=lambda r: (r["is_good_price"] + r["is_model_restaurant"] + r["is_food_safe"], -r["license_date"].year))
        return _card(state, best, f"하나만 고르면 {best['name']}! {chat_answers.about(best)}. 인증이랑 업력을 보고 골랐어유.")
    if _has(r"(제일|가장|젤)\s*(싼|싸|저렴)", message) and _has(r"중에|어디|뭐가|어느|(집|데|곳)(은|는)\s*\??$", message) and not _understood({**plain, "prefs": []}):
        known = [r for r in shops if _prices(r)]
        if not known:
            return _reply(state, "이 집들은 가격 정보가 없어유. 카드의 '자세히'에서 '지도'를 누르면 볼 수 있어유.")
        low = min(known, key=lambda r: min(_prices(r)))
        state["focus"] = low["id"]
        left = "" if len(known) == len(shops) else " 가격을 모르는 집은 빼고 견줬어유."
        return _reply(state, f"아는 가격으로는 {low['name']} 쪽이 제일 싸유. {min(_prices(low)):,}원짜리 메뉴가 있어유.{left} 지금은 바뀌었을 수 있어유.")
    if _has(r"(먹|드시|드실)\S{0,2}\s*(만한|수\s*있)", message) and _has(r"있을까|있어|있나|있어유|\?", message) and (plain["with"] or _has(r"거기|그\s*집|번째", message)) and not (plain["menus"] or plain["categories"] or plain["dongs"] or plain["place"]):
        if plain["with"]:
            _set_with(state, plain["with"])
        focus = [r for r in shops if r["id"] == state["focus"]] or shops
        return _reply(state, f"입에 맞을지까지는 장담 못 해유. 대신 파는 건 이래유. {chat_answers.dishes(focus)}.")
    if _has(OPEN, message):
        when = parse_when(message) or _now_when()
        focus = [r for r in shops if r["id"] == state["focus"]] or shops
        known = [r for r in focus if r.get("naver_hours") or r["closed_days"] or r["open_hours"]]
        shut = [r["name"] for r in known if _closed_at(r, when)]
        unknown = [r["name"] for r in focus if r not in known]
        parts = [f"{', '.join(shut)}: {when['label']} 쉬는 걸로 알고 있어유."] if shut else []
        if len(known) > len(shut):
            parts.append(f"{', '.join(r['name'] for r in known if r['name'] not in shut)}: {when['label']} 여는 걸로 알고 있어유.")
        if unknown:
            parts.append(f"{', '.join(unknown)}: 쉬는 날 정보가 없어유.")
        return _reply(state, " ".join(parts) + " 갑자기 쉴 수도 있으니 가기 전에 전화 한번 해 봐유.")
    return None


# 보여 준 집이 통째로 싫다는 말: "맘에 안 들어", "별론데", "이거 두 개 싫다니까?". 음식이나 거리가 섞이면 아니다
DISLIKE = (r"\s*((아니|아|음|흠|이거|이것들?|여기|거기|얘네|이\s*집들?|집|추천|둘|셋|두|세|네|다|전부|모두|개|곳|군데|영|좀|참|진짜|너무|그냥|나|난|저|전)"
           r"(는|은|도|가|이|들|한|해준)?\s*)*((맘|마음)에\s*(안|들지)\s*\S*|별로\S*|별론\S*|싫\S*|잘도\s*골랐\S*|(다|전부)\s*가\s*봤\S*)[\s.!?~ㅠㅜㅡ;]*")
# "여긴 면이 아니잖아": 빼 달라는 말이 아니라 그 음식을 달라는 말이다
NOT_THAT = r"(\S+?)\s*(집|가게|종류)?(이|가|은|는|도)?\s*(아니(잖|네|라고|라니|거든)|아닌데)"


def _complaint(state, message, rows):
    """보여 준 집이 마음에 안 든다는 말. 그 집들은 다시 보여 주지 않는다. 그런 말이 아니면 None."""
    if not state["last_ids"]:
        return None
    if re.fullmatch(DISLIKE, message):
        _add(state["rejected_ids"], state["last_ids"] + state["shown_ids"])  # 앞에서 넘긴 집도 다시 꺼내지 않는다
        return recommend(state, rows, "그 집들은 빼고 다시 골랐어유.", after_another=True)
    m = re.search(NOT_THAT, message)
    p = parse(m.group(1) + "집", rows) if m else None
    if m and re.search(r"(면|국수|국숫)$", m.group(1)):
        p["menus"], p["categories"] = [], ["면"]
    if not p or not (p["menus"] or p["categories"]):
        return None
    state["menus"], state["categories"], state["tags"] = [], [], []
    apply_parsed(state, {**parse("", rows), "menus": p["menus"], "categories": p["categories"]})
    _add(state["rejected_ids"], [r["id"] for r in rows if r["id"] in state["last_ids"] and not (_food_ok(state, r) and _main_food(state, r))])
    state["side"], state["phase"] = "menu", "result"  # 근처의 다른 음식은 섞지 않는다
    res = recommend(state, rows, "말씀하신 음식으로만 다시 골랐어유.", after_another=True)
    res["_note"] = "제가 엉뚱한 집을 드렸네유, 죄송해유."
    return res


SECOND_ROUND = r"(?<![\d가-힣])(2\s*차|이차)(?![원선])(?!\S*\s*(말고|빼고|안\s|됐|없))"


def _second_round(state, message, rows):
    """추천받은 뒤 "거기서 2차 갈 데": 그 집에서 가까운 술집 노포. 앞에서 말한 조건은 그대로 둔다. 그런 말이 아니면 None."""
    by_id = {r["id"]: r for r in rows}
    shops = [by_id[i] for i in state["last_ids"] if i in by_id]
    p = parse(message, rows)
    if not shops or not _has(SECOND_ROUND, message) or p["menus"] or set(p["categories"]) - {"주점"} or "카페" in message:
        return None
    named = next((r for r in shops if r["name"].replace(" ", "") in message.replace(" ", "")), None)
    if not named and _names_area(message, rows):
        return None  # "2차는 둔산동에서": 다른 동네에서 찾는 말이다
    oldest = _has(r"(제일|가장)\s*오래", message)
    base = (named or (min(shops, key=lambda r: r["license_date"]) if oldest else None)
            or shops[min(p["ordinal"] or 0, len(shops) - 1)])
    when = parse_when(message)
    if not when:  # 2차는 밥을 먹고 간다. 시간을 정했으면 1시간 반 뒤, 아니면 그날 쉬는지만 본다
        when = dict(state["when"] or {**_now_when(), "min": None})
        when["min"] = when["min"] and min(when["min"] + 90, 1439)
    bars = [(_walk_from(base["lat"], base["lng"], r), r["id"], r) for r in rows
            if r["category"] == "주점" and r["id"] != base["id"] and r["id"] not in state["rejected_ids"] and r.get("lat") and not _closed_at(r, when)]
    if not bars:
        return _reply(state, "그날 문 여는 술집 노포는 못 찾았어유.")
    bars.sort()
    near = [r for m, _, r in bars if m <= DEFAULT_RADIUS][:3]
    here = {**state, "from": None, "area": {**new_state()["area"], "spot": {"name": base["name"], "lat": base["lat"], "lng": base["lng"]}}}
    message = f"그중에 제일 오래된 집은 {base['name']}{'이에유' if (ord(base['name'][-1]) - 0xAC00) % 28 else '예유'}. " if oldest else ""
    message += (f"{base['name']}에서 걸어갈 수 있는 술집 노포예유." if near else
                f"{base['name']}에서 걸어서 {DEFAULT_RADIUS}분 안에는 술집 노포가 없어유. 제일 가까운 집으로 보여 드릴게유.")
    shown = near or [bars[0][2]]
    state["last_ids"], state["phase"], state["pending"] = [r["id"] for r in shown], "result", None
    return {"type": "result", "message": message, "widened_note": None,
            "items": [_item(here, r, None, f"{r['dong']} 술집 노포 · 인허가 기준 {date.today().year - r['license_date'].year}년") for r in shown],
            "state": state, "examples": AFTER_EXAMPLES, "_fixed": True}


def _decide(req, state, rows):
    """(응답, 손님 상황). 손님 상황은 AI ① 이 알아들은 것으로, 달수가 말할 때만 쓴다."""
    option_id = req.get("option_id")
    message = (req.get("message") or "").strip()
    for pattern in CORRECTED:
        message = re.sub(pattern, "", message)
    message = re.sub(r"(?<!노은)(?<!노은 )(오정동?\s*)?농수산물?\s*(도매)?\s*시장", "오정동", message)  # 카카오가 전주 농수산시장을 준다
    if message and not option_id and not req.get("course_start"):
        if state["hint"] and _has(r"(거기|그\s*동네|그쪽)(로|으로|서)", message) and not state["last_ids"]:
            message = re.sub(r"거기|그\s*동네|그쪽", state["hint"], message, count=1).replace("동로", "동으로")
        state["hint"] = None
        rest = _drop_gone(state, message, rows)
        if rest != message and not _has(r"[가-힣]{2}", rest):
            return (_ask(state, req.get("mode") or "chat", rows) if state["phase"] == "asking" else recommend(state, rows, "말씀대로 다시 골랐어유.")), ""
        message = rest
        edited = _edit_area(state, message, rows)
        rest = _drop_cond(state, edited)
        if rest != edited and state["phase"] != "asking" and not _has(r"[가-힣]{2}", rest.replace("봐줘", "")):
            return recommend(state, rows, "말씀대로 그 조건은 빼고 다시 골랐어유."), ""
        if rest != edited and not _has(r"[가-힣]{2}", rest.replace("봐줘", "")):
            return _ask(state, req.get("mode") or "chat", rows), ""
        message = rest
    if req.get("course_start"):
        return _course_start(state, message), ""
    if message and _has(CRISIS, message):
        return _reply(state, "많이 힘드시쥬. 혼자 견디지 마시고 지금 자살예방 상담전화 109에 전화해 봐유. 24시간 받아 줘유. 얘기 나누고 나서 따뜻한 밥 한 끼는 제가 찾아 드릴게유.", []), ""
    if message and not option_id and _has(RESTART, message):
        return _reply(new_state(), "처음부터 다시 찾아 볼게유. 가고 싶은 동네, 먹고 싶은 거, 누구랑 가는지 아는 것만 말해 줘유.", FIRST_EXAMPLES), ""
    if message and not option_id and (res := _pick_again(state, message, rows)):
        return res, ""
    if message and not option_id and (res := _complaint(state, message, rows)):
        return res, ""
    if message and not option_id and (res := _second_round(state, message, rows)):
        return res, ""
    if message and not option_id and state["last_ids"] and _dong_names(state) and _has(NEXT_AREA, message):
        res = recommend(state, rows, "옆 동네까지 넓혀서 다시 골랐어유.", after_another=True)
        by_id, what = {r["id"]: r for r in rows}, "·".join(state["menus"] or state["categories"])
        if what and res["type"] == "result" and _far_from(state, rows) and not any(_food_ok(state, by_id[it["nopo"]["id"]]) for it in res["items"]):
            res["_none"] = f"옆 동네까지 봐도 걸어서 {DEFAULT_RADIUS}분 안에 {what} 노포는 더 없어유. 대신 가까운 {'·'.join(it['nopo']['name'] for it in res['items'])} 어때유?"
        return res, ""
    if message and not option_id and _wants_other_area(state, message):
        _forget_area(state)
        if not _names_area(message, rows):
            apply_parsed(state, parse(_no_negated(message), rows))  # "다른 동네에서 국밥"이면 국밥은 챙긴다
            return _ask_area(state, rows), ""
    plain = parse(message, rows)
    if message and not option_id:
        if plain["ordinal"] is not None and plain["ordinal"] < len(state["last_ids"]) and "하나" not in message:
            state["focus"] = state["last_ids"][plain["ordinal"]]
        elif _has(r"거기|거긴|그\s*집|그곳|그거|그것|그건", message) and state["focus"] in state["last_ids"]:
            plain["ordinal"] = state["last_ids"].index(state["focus"])
            plain["another"] = plain["another"] or _has(rf"(거기|그\s*집|그곳|그거|그것|그건){NEGATION}", message)
        elif not state["last_ids"] and _has(THAT_OUT, message) and _has(THAT_FOOD, message) and not (plain["menus"] or plain["categories"]):
            _add(plain["ex_menus"], state["menus"])
            _add(plain["ex_categories"], state["categories"])
        elif state["last_ids"] and _has(THAT_OUT, message):
            # "그거 말고": 가게를 바꾸는지 음식을 바꾸는지 말에서 찾고, 모르면 묻는다
            foods = state["menus"] or state["categories"]
            if plain["menus"] or plain["categories"] or not foods or _has(THAT_SHOP, message):
                plain["another"] = True
            elif _has(THAT_FOOD, message):
                _add(plain["ex_menus"], state["menus"])
                _add(plain["ex_categories"], state["categories"])
                plain["another"] = True
            else:
                food = foods[0]
                return _reply(state, f"가게만 바꿔 볼까유, 아니면 {food} 말고 다른 음식으로 찾아 볼까유?",
                              ["다른 집 보여 줘", f"{food} 말고 다른 음식"]), ""
        if res := _follow_up(state, message, rows, plain):
            return res, ""
        said = any(plain[k] for k in ("place", "districts", "dongs", "menus", "categories", "tags", "ex_menus", "ex_categories", "ex_tags",
                                      "ex_moods", "with", "quiet", "walk_min", "when", "no_price", "outside", "far", "another")) or _said_areas(message, rows, False)
        # 추천 전에 "룸 있는 집"은 묻는 말이 아니라 조건이다
        said = said or (not state["last_ids"] and _has(r"(있|되|하|쓰)는\s*(집|데|곳)", message))
        shop = None if plain["another"] or plain["with"] or plain["when"] else chat_answers.named_shop(message, rows)
        if shop:
            state["last_ids"], state["phase"], state["pending"] = [shop["id"]], "result", None
            _add(state["shown_ids"], [shop["id"]])
            text = chat_answers.answer(message, [shop], None, len(rows), _ME.get()["pop"]) or f"{shop['name']}, 저도 아는 집이에유. {chat_answers.about(shop)}."
            return {"type": "result", "message": text, "widened_note": None, "items": [_item(state, shop, None, f"{shop['dong']} 노포 · 인허가 기준 {date.today().year - shop['license_date'].year}년")],
                    "state": state, "examples": AFTER_EXAMPLES, "_fixed": True}, ""
        if _has(r"(제일|가장|젤)\s*오래된\s*(노포|집|가게|식당|데|곳)?\S{0,2}\s*(어디|뭐|알려|추천|\?|$)", message) and (not said or "대전" in message) and not state["last_ids"] and not any(state["area"].values()):
            top = sorted(rows, key=lambda r: (r["license_date"], r["id"]))[:3]
            state["last_ids"], state["phase"], state["pending"] = [r["id"] for r in top], "result", None
            _add(state["shown_ids"], state["last_ids"])
            return {"type": "result", "message": "대전에서 인허가가 제일 오래된 노포 세 곳이에유. 지금 문을 열었는지는 따로 안 봤어유.", "widened_note": None, "state": state, "examples": AFTER_EXAMPLES, "_fixed": True,
                    "items": [_item(state, r, None, f"{r['dong']} 노포 · 인허가 기준 {date.today().year - r['license_date'].year}년") for r in top]}, ""
        odd = re.search(chat_answers.NOT_OLD, message)
        dish = next((d for d, word in DISHES.items() if odd and re.search(word, odd.group())), None)  # 스시라고 해도 메뉴판의 초밥을 찾는다
        if odd and not any(re.search(ON_BOARD.get(dish, dish) if dish else rf"{odd.group()}(?!당)", f"{r['name']} {' '.join(m['name'] for m in r.get('menus') or [])}") for r in rows):
            return _reply(state, f"{odd.group()} 하는 노포는 제가 아는 집 중엔 없어유. 칼국수나 국밥, 고기처럼 다른 걸 말해 주면 찾아 볼게유."), ""
        # 조건이 섞인 말은 추천으로 간다. 추천한 뒤 "칼국수 얼마야", "왜 골랐어"만 예외
        if not said or (state["last_ids"] and _has(r"얼마(?!나)|얼만|왜\s*(추천|골랐|고른)", message)):
            by_id = {r["id"]: r for r in rows}
            if state["last_ids"] and _has(r"(걸어서|도보).{0,6}(얼마|몇\s*분)|얼마나\s*걸(려|리|어)|몇\s*분|(걸어|걸을|걷기)\S*\s*(만\s*(해|하|한가)|괜찮|수\s*있(어|나|을))", message):
                ids = state["last_ids"] if plain["ordinal"] is None else state["last_ids"][plain["ordinal"]:][:1]
                walks = [(by_id[i]["name"], *_walk(state, by_id[i])[:2]) for i in ids if i in by_id]
                told = [f"{name}: {frm}에서 걸어서 {m}분" for name, m, frm in walks if m is not None and m <= 60]
                if told:
                    return _reply(state, " / ".join(told) + "쯤이에유. 다른 데서 출발하시면 카드의 '길찾기'를 눌러 봐유."), ""
            tell = lambda: chat_answers.answer(message, [by_id[i] for i in state["last_ids"] if i in by_id], plain["ordinal"], len(rows), _ME.get()["pop"])
            text = tell()
            if not state["last_ids"] and plain["ordinal"] is not None and _has(r"집|가게|식당", message):
                text = chat_answers.NO_SHOPS  # 아직 보여 준 집이 없는데 "두 번째 집"을 묻는다
            if text == chat_answers.NO_SHOPS and (state["from"] or any(state["area"].values()) or state["menus"] or state["categories"]):
                # 들은 조건이 있으면 "아직 없어유"만 되풀이하지 않고 그걸로 먼저 찾은 뒤 답한다
                _add(state["cautions"], chat_answers.cautions(message))
                res = recommend(state, rows, "이 집들은 어때유?")
                if res["type"] == "result":
                    res["_note"] = "아직 골라 드리기 전이라, 들은 조건으로 먼저 찾아 봤어유."
                    if "info" not in chat_answers.cautions(message) and not _has(chat_answers.CHOOSE, message):
                        res["_tail"] = tell()
                return res, ""
            if text:
                return _reply(state, text, None if state["last_ids"] else FIRST_EXAMPLES), ""
        _add(state["cautions"], chat_answers.cautions(message))
    if option_id:  # 버튼을 누르면 AI ① 을 건너뛴다 (기획서 4-1 토큰 아끼기)
        return _decide_option(req, state, rows, option_id), ""
    p = (understand(message, state, rows, req.get("session_id")) if message else None) or plain
    if message:
        _fix_ai(p, plain, state, message, rows)
    if message:
        # 새 음식을 말하면 앞에서 고른 쪽은 잊는다
        sides = [k for pattern, k in ((r"거리\S*\s*(더\s*|제일\s*)?중요", "distance"), (r"(음식|메뉴)\S*\s*(더\s*|제일\s*)?중요", "menu")) if _has(pattern, message)]
        state["side"] = sides[0] if sides else "distance" if plain["far"] else None if p["menus"] or p["categories"] else state["side"]
        if state["last_ids"] and _has(r"비슷한\s*(집|데|곳|거|음식)|같은\s*(메뉴|종류|음식)", message) and not (p["menus"] and plain["menus"]):
            i = plain["ordinal"] or 0
            like = next((r for r in rows if r["id"] == state["last_ids"][min(i, len(state["last_ids"]) - 1)]), None)
            if like:
                p["menus"], p["categories"] = ([like["menu_keyword"]], []) if like["menu_keyword"] else ([], [like["category"]])
                p["tags"], p["another"], p["far"], p["offtopic"], p["unknown_data"] = [], False, False, False, False
                _add(state["rejected_ids"], [like["id"]])
    if message and _has(SECOND_ROUND, message) and "1차" not in message and not (p["menus"] or p["categories"]):
        p["categories"], p["offtopic"], p["unknown_data"] = ["주점"], False, False  # "둔산에서 2차 갈 데"는 술집을 찾는 말이다
    late = _has(rf"({TRAIN})\S*\s*(놓쳤|취소)", message)
    if message and late and "train" in state["cautions"]:
        _remove(state["cautions"], ["train"])
        state["max_walk_min"] = state["walk_said"] = None
        p["offtopic"] = p["unknown_data"] = p["far"] = False
    if "train" in state["cautions"] and _has(r"(그\s*안에|시간\s*안에|그때까지|그\s*전에).{0,8}(먹|가능|되|돼)", message):
        res = _ask(state, req.get("mode") or "chat", rows) if state["phase"] == "asking" else _reply(state, "")
        res["_note"] = f"먹는 시간은 집마다 달라서 장담은 못 해유. 그래서 걸어서 {TRAIN_WALK}분 안에서만 찾고 있어유."
        return res, ""
    if message and not p.get("when"):
        p["when"] = parse_when(message)  # 날짜·시간은 AI ① 이 아니라 규칙이 읽는다
    if message and state["phase"] in ("result", "priority") and _has(r"가까운\s*(데|곳|집)|더\s*가까|좀\s*멀|너무\s*멀", message) and not _has(r"안\s*멀", message):
        p["far"] = not p["walk_min"]  # AI 가 '거리 우선'으로만 읽으면 같은 3곳이 순서만 바뀌어 나온다
    return _decide_message(req, state, rows, message, p), p.get("context", "")


def _fix_ai(p, plain, state, message, rows=()):
    """AI ① 이 자주 잘못 읽는 것을 낱말로 바로잡는다."""
    for k, banned in (("menus", "exclude_menus"), ("categories", "exclude_categories"), ("tags", "exclude_tags"), ("moods", "exclude_moods")):
        # AI 가 "칼국수 패스"를 칼국수로, "칼국수도 추가"를 아무 말 아닌 것으로 적는다. 말한 낱말이 뚜렷하면 그대로 따른다
        out = [x for x in plain["ex_" + k] if x not in plain[k]]
        p[k] = [x for x in p[k] if x not in out]
        _add(p["ex_" + k], out)
        back = [x for x in plain[k] if x in state[banned]]
        _add(p[k], back)
        p["ex_" + k] = [x for x in p["ex_" + k] if x not in back]
        if out or back:
            p["offtopic"] = p["unknown_data"] = False
        if back and plain["adding"] and not (state["menus"] or state["categories"] or state["tags"]):
            _remove(state[banned], back)  # "고기도 괜찮아"는 빼지 말라는 말이지, 고기만 찾으라는 말이 아니다
            p[k], p["again"] = [x for x in p[k] if x not in back], True
    p["adding"] = plain["adding"]
    for k in ("menus", "categories", "tags", "moods"):
        said = [x for x in plain[k] if x not in plain["ex_" + k]]  # "그거 말고 다른 칼국숫집": 칼국수는 찾는 것이다
        p["ex_" + k] = [x for x in p["ex_" + k] if x not in said]
    if _has(THAT_OUT, message):  # 추천 전에는 방금 물은 것이 싫다는 말이다. 찾던 음식은 그대로 둔다
        p["another"], p["offtopic"], p["unknown_data"] = bool(state["last_ids"]) or plain["another"], False, False
        for k in ("ex_menus", "ex_categories", "ex_tags", "ex_moods"):
            p[k] = [x for x in p[k] if x in plain[k]]  # 손님이 직접 말한 것만 뺀다
    if state["last_ids"] and not plain["no_price"] and _has(TOO_DEAR, message):
        # "너무 비싸": 보여 준 집 중 착한가격업소가 아닌 집은 다시 보여 주지 않는다
        shown = state["last_ids"] if plain["ordinal"] is None else state["last_ids"][plain["ordinal"]:][:1]
        _add(state["rejected_ids"], [r["id"] for r in rows if r["id"] in shown and not r["is_good_price"]])
        p["offtopic"], p["unknown_data"], p["again"] = False, False, True
        _add(p["prefs"], ["price"])
    if plain["ordinal"] is not None and plain["another"]:
        p["ordinal"], p["another"], p["offtopic"], p["unknown_data"] = plain["ordinal"], True, False, False
    if "해장국" in message:
        p["tags"] = [t for t in p["tags"] if t != "해장"]  # 해장국을 먹자는 말이지, 해장되는 아무 음식이 아니다
        p["menus"] = plain["menus"] or p["menus"]
    if _has(r"한정식|백반|기사\s*식당|가정식", message):
        p["menus"], p["categories"] = ["찌개·백반"], []
    dishes = [d for d, word in DISHES.items() if (m := re.search(word, message)) and not _negated(message, m.start(), m.end())
              and not (state["last_ids"] and re.match(r"\S{0,2}\s*없으면", message[m.end():]))]  # "라면 없으면 짬뽕"은 짬뽕을 찾는 말이다
    if dishes:
        p["menus"], p["categories"], p["tags"] = dishes, [], []  # AI 는 목록에 없는 라면을 칼국수로 바꿔 적는다
        p["ex_menus"] = [m for m in p["ex_menus"] if m in plain["ex_menus"]]
    if _has(NO_YEARS, message):
        state["min_years"], p["min_years"], p["offtopic"], p["unknown_data"] = None, None, False, False
        p["no_matter"] = p.get("no_matter", []) + ["years"]
        p["again"] = True
    p["max_price"] = plain["max_price"]
    if _has(NOT_SPICY, message) and plain["ex_menus"]:
        p["ex_menus"] = p["ex_menus"] + [m for m in plain["ex_menus"] if m not in p["ex_menus"]]
        p["menus"] = [m for m in p["menus"] if m not in p["ex_menus"]]
        if len(SPICY_MENUS & set(state["menus"])) > 1:  # "매운 거"로 넣은 메뉴 묶음이면 짬뽕도 같이 잊는다
            _remove(state["menus"], SPICY_MENUS)
            if not _has(r"짜장|자장|짬뽕|중국집|중식", message):
                _remove(p["menus"], SPICY_MENUS)
        p["offtopic"] = p["unknown_data"] = False
    if state["cautions"] and _has(r"고기\S?\s*(괜찮|먹어도|먹을\s*수)", message) and not _has(r"고기\s*(말고|빼)", message):
        plain["categories"] = [c for c in plain["categories"] if c != "고기"]
        p["categories"] = [c for c in p["categories"] if c != "고기"]  # "땅콩 알레르기 … 고기는 괜찮아"는 고깃집을 찾는 말이 아니다
    if plain["when"] and _has(r"(해|열어|여나|하나|영업)\S{0,3}\?", message):
        p["offtopic"] = p["unknown_data"] = False  # 추천 전에 "일요일에도 해?"는 그날 여는 집을 찾는 말이다
    if plain["no_price"]:
        p["no_price"], p["prefs"] = plain["no_price"], [k for k in p["prefs"] if k != "price"]
    if plain["walk_min"] and not plain["far"]:
        p["walk_min"], p["far"], p["another"] = plain["walk_min"], False, plain["another"]  # "멀면 안 돼"는 보여 준 집이 싫다는 말이 아니다
    if _has(r"(no|not|don'?t|can'?t|without)\b.{0,15}\bbeef", message.lower()):
        p["ex_menus"] = p["ex_menus"] + ["소고기"]
        p["offtopic"] = p["unknown_data"] = False
    if p.get("by_ai"):
        if p["place"] == "daejeon_station" and not plain["place"] and _has(r"[가-힣]{2}(?<!기차)역", message):
            p["place"] = None  # "중앙로역"을 대전역으로 적는다
        if _has(PEOPLE, message) or _has(SHORT_TIME, message):
            p["walk_min"] = plain["walk_min"]
        dong = p["dongs"][0][0] if p["dongs"] else None
        if dong and dong[:-1] not in message and state["area"].get("near") and any(r["dong"] == dong and _area_ok(state, r) for r in rows):
            p["dongs"], p["districts"] = [], []  # "더 저렴한 데"에 앞에서 말한 유성온천을 봉명동으로 되풀이해 적는다
        if plain["menus"] and p["menus"] and not dishes and not set(plain["menus"]) & set(p["menus"] + p["ex_menus"]):
            p["menus"] = list(plain["menus"])  # "삼겹살"이라고 했는데 돈가스로 적는다
        if plain["quiet"] and "주점" in state["categories"] and "주점" not in plain["ex_categories"]:
            p["ex_categories"] = [c for c in p["ex_categories"] if c != "주점"]
        # "50년 넘은 집"을 백년가게로, "혼자", "오래된 집"을 골목안으로 적는다
        p["moods"] = [m for m in p["moods"] if not (m in MOOD_SAID and not _has(MOOD_SAID[m], message))]
        if plain["categories"] and not plain["menus"] and p["menus"] and not any(w in message for m in p["menus"] for w in m.split("·")):
            p["menus"], p["categories"] = [], list(plain["categories"])  # 해장국 추천 뒤 "술 한잔 할 데도"에 AI 가 앞 메뉴를 다시 적는다
        if plain["menus"]:
            p["ex_tags"] = [t for t in p["ex_tags"] if t in plain["ex_tags"]]  # "칼국수, 사골육수 말고"에 국물을 통째로 빼면 칼국수가 하나도 안 남는다
        if p["with"] == "연인" and plain["with"] != "연인":
            p["with"] = plain["with"]  # "둘이서"라고만 했는데 연인으로 적는다
        if p["with"] == "부모" and plain["with"] == "연인":
            p["with"] = "연인"  # "남편은 고기"를 가족(어른)으로 적으면 술집이 빠진다
        if p["with"] == "아이" and not plain["with"] and not _has(r"애|아이(?!고|구)|아기|손주|손자|손녀|\d\s*살|조카|kid|child|son|daughter", message):
            p["with"] = None  # "아이고 야야"
        # 머뭇거리는 말은 딴소리가 아니라 다음 질문으로 넘어가면 되는 말이다
        if p["offtopic"] and (_has(r"모르겠|몰라|글쎄|처음", message) or not _has(r"[가-힣A-Za-z0-9]{2}", message)):
            p["offtopic"] = False
        if not p["with"] and not (p["offtopic"] or p["unknown_data"] or p["outside"]):
            p["with"] = plain["with"]  # "둔산동 데이트"에서 동네만 챙긴다
        if _has(r"(?<![가-힣])고기(?!\s*(국수|만두))", message) and "고기" in plain["categories"] and not plain["menus"]:
            p["categories"], p["menus"] = ["고기"], []  # "고기는 어때"를 두루치기로 바꿔 적는다
        if p["with"] == "여럿" and _has(PAST_EVENT, message):
            p["with"] = plain["with"]
            p["moods"] = [m for m in p["moods"] if m != "넓은가게" or m in plain["moods"]]
        if p["menus"] and p["categories"]:  # "국밥"에 '밥·국' 전체를, "고기"에 돈가스를 덧붙인다. 손님이 말한 쪽만 남긴다
            if plain["menus"] and not plain["categories"]:
                p["categories"] = []
            elif plain["categories"] and not plain["menus"]:
                p["menus"] = []
        if p["another"] and not _has(r"말고|말구|빼|싫|제외|아니|안\s|못|질|물리|물려|별로|어제|먹었", message):
            for k in ("ex_menus", "ex_categories", "ex_tags", "ex_moods"):
                p[k] = [x for x in p[k] if x in plain[k]]  # "그람 딴 디는"에 앞 음식을 전부 뺀다. "칼국수 패스"처럼 말한 것은 뺀다
        if p["far"] and p["walk_min"] and not p["another"]:
            p["far"] = False  # "다리가 아파서 멀리는 못 가": 걷는 시간을 줄이는 말이지, 보여 준 집이 다 싫다는 말이 아니다
    if _has(FAR_OK, message):  # "좀 멀어도 돼요"를 '가까운 데가 좋다'로 적는다
        p["far"], p["prefs"] = False, [k for k in p["prefs"] if k != "distance"]
        _remove(state["prefs"], ["distance"])
    if state["from"] and p["place"] and _has(r"들르|들렀|들려", message):
        p["place"] = None  # 들를 곳은 출발지가 아니다
    drop = {"pork": (chat_answers.PORK_MENUS, []), "veg": (chat_answers.MEAT_MENUS + chat_answers.FISH_MENUS, ["고기", "해산물"]),
            "fish": (chat_answers.FISH_MENUS, ["해산물"]), "soft": (chat_answers.TOUGH_MENUS, [])}
    for kind in state["cautions"]:
        menus, cats = drop.get(kind, ([], []))
        if kind in chat_answers.cautions(message) or (kind == "pork" and "돼지" in message):
            p["ex_menus"] = [m for m in p["ex_menus"] if m in plain["ex_menus"]]  # AI 가 짐작으로 뺀 것(백숙)은 거둔다
            p["offtopic"] = p["unknown_data"] = False
            if kind == "pork":  # '돼지고기'의 '고기'. 소고기·닭집까지 빼거나 찾지 않는다
                p["categories"], p["ex_categories"] = [[c for c in v if c != "고기"] for v in (p["categories"], p["ex_categories"])]
        else:
            menus = [m for m in menus if m not in plain["menus"]]  # 나중에 "국밥"이라고 직접 말하면 그건 찾아 준다
        _add(state["diet_out"], [x for x in menus + cats if x not in state["exclude_menus"] + state["exclude_categories"]])
        p["menus"] = [m for m in p["menus"] if m not in menus]
        p["categories"] = [c for c in p["categories"] if c not in cats]
        p["ex_menus"] = p["ex_menus"] + [m for m in menus if m not in p["ex_menus"] + state["exclude_menus"]]
        p["ex_categories"] = p["ex_categories"] + [c for c in cats if c not in p["ex_categories"] + state["exclude_categories"]]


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
    if option_id == "area:other":
        _forget_area(state)
        return _ask_area(state, rows)
    if option_id != "any":
        _apply_option(state, option_id)
    return _ask(state, req.get("mode") or "chat", rows)


def _decide_message(req, state, rows, message, p):
    # '갤러리아 근처'처럼 기준점이 아닌 곳: 그 곳 동네로 바꿔 찾고, 왜 그 동네인지 앞에 붙인다
    spot_note = None
    near = None if p["place"] else next((t for t in NEAR_TAGS if _has(t[0], message)), None)
    wanted = _no_negated(message)
    wanted = re.sub(r"(?<=[가-힣])\d동", "동", wanted)  # 갈마1동 → 갈마동
    flat = wanted.replace(" ", "")
    said = _said_areas(wanted, rows, state["pending"] == "area")
    office = re.search(r"(?<![가-힣])(중|동|서|유성|대덕)구청", wanted)
    if office and not said:  # '서구청'은 서구 전체가 아니라 그 건물이다
        p["spot"], p["districts"], p["dongs"] = f"대전 {office.group()}", [], []
        p["outside"] = p["here"] = p["another"] = p["far"] = p["offtopic"] = p["unknown_data"] = False
    if len(said) == 1 and p["dongs"] and p["dongs"][0][0][:-1] not in wanted:
        p["dongs"] = []  # AI ① 은 노포가 있는 동만 고를 수 있어, 없는 동을 비슷한 이름으로 바꿔 적는다 (도안동 → 도룡동)
    exact = len(said) == 1 and len(said[0][1]) == 1  # "유성 봉명동"은 봉명동만 찾는다
    if len(said) == 1 and (near or p["place"] or p["dongs"]):
        said = []  # 한 곳은 이미 알아들었다
    if said and p["place"] and not _has(r"[,/·]|나\s|이나|이랑|랑\s|또는|혹은|아니면", wanted):
        said = []  # "대전역 중앙시장"은 두 곳이 아니라 대전역 근처의 한 곳이다
    if len(said) == 1 and not said[0][1]:
        p["spot"], p["districts"], said = said[0][0], [], []  # 노포가 없는 동: 아래에서 위치를 찾아 가까운 곳으로 안내한다
        p["outside"] = p["here"] = p["unknown_data"] = p["offtopic"] = False
    empty = [n for n, d, _ in said if not d]
    said = [_nearby_area(n, rows) if not d else (n, d, g) for n, d, g in said]
    said = [a for a in said if a]
    if said:
        if empty:
            spot_note = f"{'·'.join(empty)}엔 노포가 없어서 가까운 동네로 같이 찾아 볼게유."
        # 여러 동네를 말하면 다 찾는다. AI 가 하나만 골랐거나 딴 이야기로 봤어도 이쪽이 맞다
        near = p["place"] = None
        p["outside"] = p["here"] = p["unknown_data"] = p["offtopic"] = False
        alias = ("·".join(n for n, _, _ in said), list(dict.fromkeys(x for _, d, _ in said for x in d)),
                 list(dict.fromkeys(x for _, _, g in said for x in g)))
    else:
        alias = None if (p["place"] or near or exact) else next(((n, d, g) for n, d, g in ALIASES if n.replace(" ", "") in flat and len(d) > 1 and n + "동" not in flat), None)
    if near:
        # 팀이 태깅해 둔 랜드마크 근처 노포로 찾는다 (AI 가 봉명동처럼 동으로 바꿔 적었어도 이쪽이 더 정확)
        p["near"], p["dongs"], p["districts"], p["spot"] = near, [], [], None
    elif alias:
        # 여러 동에 걸친 별칭 (원도심, 중앙로, 둔산…): 그 동들 안에서 찾는다. 동 하나짜리는 원래 동 찾기로 충분
        p["alias"], p["dongs"], p["districts"], p["spot"] = alias, [], [], None
    elif p["dongs"] and not p["place"] and len(p["dongs"]) == 1:
        # '둔산동 갤러리아' — 동은 그대로 쓰고, 같은 동 안의 건물이면 거리만 거기서 잰다
        name = p.get("spot") or _spot_name(message.replace(p["dongs"][0][0], " "))
        g = _geocode(name) if name and name not in p["dongs"][0][0] else None
        if g and g["daejeon"] and g["dong"] == p["dongs"][0][0]:
            p["dong_spot"] = {"name": g["name"], "lat": g["lat"], "lng": g["lng"], "exact": True}
    elif not (p["place"] or p["districts"] or p["dongs"] or p["outside"] or p["here"] or p["another"] or p["far"]
              or p["offtopic"] or p["unknown_data"]):
        said = _unknown_place(state, p, message, rows)
        if said and not said[1]:
            return _reply(state, said[0], [])
        if said:
            spot_note = said[0]
            p["spot_area"] = said[1]
    res = _decide_after_place(req, state, rows, message, p)
    if spot_note and res.get("message"):
        res["_note"] = spot_note
        if res["type"] == "question" and "없어" in spot_note:
            res["_note"] += f" {OTHER_AREA}"
            res["options"].insert(0, {"id": "area:other", "label": "다른 동네 고르기"})
    return res


def _decide_after_place(req, state, rows, message, p):
    if state["question_count"] == 0:
        state["question_count"] = 1  # 화면이 보여 준 첫 질문 ("오늘 어떤 상황이셔유?")
        state["asked"].append("first")
    by_ai = p.get("by_ai", False)
    understood = _understood(p)

    if p["outside"] and not (p["place"] or p["districts"] or p["dongs"] or ("대전" in message and not by_ai)):
        return _reply(state, "지금은 대전만 알려 드려유. 대전 어디로 가실지 말해 봐유.", [])
    if _has(GREETING, message.lower()) and not _understood({**p, "when": None}):
        return _reply(state, "안녕하세유, 달수예유. 오늘 어떤 상황이셔유? '대전역 근처 국밥'처럼 말해 주면 노포 3곳 골라 드릴게유.", FIRST_EXAMPLES)
    if _has(SAD, message) and not _understood({**p, "when": None}):
        return _reply(state, "에구, 속상하셨겄네유. 그럴 땐 뜨끈한 거 한 그릇이 좀 낫쥬. 어디 근처로 찾아 볼까유?", FIRST_EXAMPLES)
    for mood, text in ((TIRED, "에구, 오늘 고생 많으셨네유."), (GLAD, "좋은 날이네유! 맛난 거 드셔야쥬.")):
        if _has(mood, message) and not _understood({**p, "when": None}):
            return _reply(state, f"{text} 어디 근처로 찾아 볼까유?", FIRST_EXAMPLES)
    if (p["offtopic"] or _has(OFFTOPIC, message)) and not _understood({**p, "when": None}):  # "오늘 주식 뭐 사?"의 '오늘'만으로 찾기로 넘어가지 않게
        return {"type": "refuse", "message": REFUSE, "state": state, "examples": []}
    if p["unknown_data"] and not understood and not (p["far"] or p["another"]):
        return _reply(state, "그건 지도 몰라유. 가기 전에 전화 한번 해 봐유.")
    if p["here"] and not p["place"] and not state["from"] and not (p["districts"] or p["dongs"] or p.get("near") or p.get("alias") or p.get("spot_area")):
        return _reply(state, "지금 어디신지 말해 봐유. 대전역, 성심당처럼 말해 주면 거기서 재 볼게유.", [])


    # 추천을 받은 뒤: 더 묻지 않고 바로 다시 추천한다 (기획서 5-1 추천 후)
    if state["phase"] in ("result", "priority"):
        if state["phase"] == "priority" and state["priority"] and (p["another"] and not understood):
            return priority_page(state, rows, "다음 집들이에유.")
        if state["phase"] == "priority" and not p["another"]:
            # "뭐가 제일 중요해유?"에 말로 답함: "가격이요", "분위기 좋은 데"
            # AI ① 은 하나만 고르므로 둘 이상은 낱말로 읽는다. "가까운 국밥집"처럼 음식을 새로 말하면 아래에서 다시 추천한다
            said = _said_priorities(message)
            if p["menus"] or p["categories"]:
                said = []
            elif by_ai and len(said) < 2:
                said = [p["priority"]] if p["priority"] else ([] if understood else said)
            if said:
                state["priority"] = "+".join(said)
                state["priority_offset"] = 0
                names = dict((i[3:], lb) for i, lb in PRIORITY_OPTIONS)
                return priority_page(state, rows, f"{'·'.join(names[k] for k in said)} 기준으로 줄 세워 봤어유.")
        was = json.dumps([state[k] for k in COND])
        anything = _has(r"아무거나", message) and not _understood(parse(message, rows)) and bool(state["menus"] or state["categories"] or state["tags"])
        if anything:
            p["another"] = False  # 음식은 이제 아무거나 좋다는 말
        if (p["menus"] or p["categories"] or "해장" in p["tags"]) and not p.get("adding") or anything:
            # 추천 뒤 "칼국수로 바꿔 줘": 새 메뉴는 앞 메뉴에 더하지 않고 바꾼다
            state["menus"], state["categories"], state["tags"] = [], [], []
        if (p["districts"] or p["dongs"] or p.get("near") or p.get("alias") or p.get("spot_area")) and not p["place"]:
            state["from"] = None  # 동네를 바꾸면 앞에서 말한 출발지(대전역 등)에서 재지 않는다
        changed = apply_parsed(state, p)
        if p["another"] and json.dumps([state[k] for k in COND]) == was:
            changed = False  # 칼국수 추천 뒤 "다른 칼국숫집": 같은 음식을 또 말한 것이지 조건을 바꾼 게 아니다
        if p["place"] and not (p["districts"] or p["dongs"]) and not any(_area_ok(state, r) for r in rows):
            state["area"] = new_state()["area"]  # 새 출발지에서 걸어갈 수 없는 동네가 앞말에서 남아 있으면 잊는다 (둔산동 → 대전역 출발)
        if p["far"] and not state["from"] and not state["area"].get("spot"):
            # 어디서 먼지 모르면 '더 가까운 데'를 고를 수 없다. 출발지를 먼저 묻는다
            return _reply(state, "어디서 출발하셔유? 대전역, 성심당처럼 말해 주면 거기서 가까운 데로 다시 골라 볼게유.", [])
        if p["far"] or p["another"]:
            msg = _reject(state, p, rows)
            state["phase"] = "result"
            # 조건을 바꾸지 않고 "다른 데"만 말했을 때만 '다 넘김'으로 본다
            return recommend(state, rows, msg, after_another=p["another"] and not p["far"] and not changed and not (p["ordinal"] is not None and _has(OUT, message)))
        if changed or anything or p.get("again") or set(chat_answers.cautions(message)) - {"info"}:
            state["phase"] = "result"
            return recommend(state, rows, "말씀대로 다시 골랐어유.")
        if state["phase"] == "priority" and not state["priority"]:
            # 기준을 물었는데 못 알아들었으면 딴소리하지 않고 무엇을 말하면 되는지 다시 알려 준다
            again = priority_question(state)
            again["message"] = "제가 못 알아들었어유. 거리, 가격, 위생, 메뉴, 업력, 분위기 중에 하나나 둘을 말해 줘유."
            return again
        if _has(r"상관\s*없|아무거나|괜찮|둘\s*다", message):
            return _reply(state, "그럼 위에 있는 집 중에서 편한 데로 가시면 돼유. 다른 집도 보려면 '더 추천받기'를 눌러 봐유.")
        if _has(r"(안|못)\s*(먹|드)", message):
            return _reply(state, "그 재료가 들어가는지는 제가 확인을 못 해유. 가기 전에 꼭 전화로 물어봐 줘유.")
        return _reply(state, "제가 잘 못 알아들었어유. '좀 멀다', '국물 말고', '다른 데 보여 줘'처럼 말해 봐유.")

    # 묻는 중
    if (p["menus"] or p["categories"]) and not p.get("adding"):
        state["menus"], state["categories"] = [], []  # "고기" 뒤에 "아니 냉면": 새로 말한 음식으로 바꾼다
    apply_parsed(state, p)
    if state["from"] and not p["place"] and any(v for v in state["area"].values()) and not any(_area_ok(state, r, ("distance",)) for r in rows):
        state["from"] = state["max_walk_min"] = None  # 새로 말한 동네까지 걸어갈 수 없으면 앞에서 말한 출발지를 잊는다 (대전역 출발 → 유성)
    # "분위기는 상관없어"처럼 미리 말한 것은 다시 묻지 않는다 (AI 가 알아들었을 때만)
    state["asked"] += [k for k in p.get("no_matter", []) if k not in state["asked"]]
    if state["pending"] and state["pending"] not in state["asked"]:
        state["asked"].append(state["pending"])
    if p["far"] or p["another"]:
        return recommend(state, rows, "찾아 놨어유.")
    return _ask(state, req.get("mode") or "chat", rows)
