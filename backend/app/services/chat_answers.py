"""추천이 아닌 말에 답하기: 인사, 추천한 집의 가격·영업시간, 우리가 모르는 것. AI 없이 DB 에 있는 것만 말한다.

chat.py 의 _decide 가 AI ① 보다 먼저 부른다. 음식·동네 같은 조건이 섞인 말은 chat.py 가 걸러서 여기 오지 않는다.
"""

import re

THANKS = r"고마|고맙|감사|땡큐|thank|ㄱㅅ|수고"
BYE = r"(아|야|아니|그냥|이제)?\s*(됐어|됐다|됐고|안\s*먹\S*|그만\S*|꺼져\S*)(\s*(됐어|안\s*(먹|해)\S*|그만\S*|할래|요|유))*[\s.!~ㅋㅠ]*"
PRICE = r"얼마(?!나)|얼만|가격\S*\s*(알려|어떻|어떤|궁금)|가격(이랑|하고|과|,)|메뉴판|how\s*much|price"
NO_DATA = r"예약|웨이팅|대기|줄\s*(서|길)|콜키지|반려|애견|강아지|와이파이|화장실|카드\s*되|놀이방|놀이터|아기\s*의자|유아|계단|엘리베|문턱|룸\s*(있|되)|개인실|포장|배달(?!\s*(중|기사|일|하다|갔))|흡연|콘센트|조미료|24\s*시간"
PARKING = r"주차|차\s*(를\s*)?(댈|대고|세울|세워)"
CHOOSE = r"(번째?|번|여기|거기|그\s*집|이\s*집)\s*(으로|로)?\s*(할게|할래|갈게|갈래|가자|결정|정했)|(번째|그|이)\s*(집|데|곳)?\s*(이|가)?\s*(낫겠|좋겠|맘에\s*들|마음에\s*들)"
NO_SHOPS = "아직 골라 드린 집이 없어유. 동네나 먹고 싶은 걸 말해 주면 먼저 찾아 볼게유."
NOT_OLD = r"파스타|스파게티|햄버거|버거|초밥|스시|쌀국수|마라탕|마라샹궈|스테이크|타코|샐러드|브런치|카레|라멘|일식|태국\s*음식|베트남\s*음식"  # 노포에 없을 수 있는 음식. AI 가 파스타를 칼국수로 바꿔 듣는다

# 재료·시설처럼 잘못 믿으면 곤란한 조건. 맞춰서 빼 보되, 확인하지 못한다는 것을 추천할 때마다 알린다
PORK_MENUS = ["삼겹살", "순대", "감자탕", "두루치기", "두부두루치기", "족발·보쌈", "돈가스·경양식", "짜장·짬뽕", "곱창·막창", "만두"]
MEAT_MENUS = PORK_MENUS + ["갈비", "국밥", "닭갈비·닭볶음", "백숙·삼계탕", "설렁탕·곰탕", "소고기", "추어탕", "오리", "해장국", "보신탕", "치킨·통닭"]
FISH_MENUS = ["회", "아귀·해물찜", "낙지·쭈꾸미", "생선구이", "복어"]
TOUGH_MENUS = ["곱창·막창", "족발·보쌈", "갈비", "삼겹살", "오리", "낙지·쭈꾸미", "치킨·통닭"]  # 이가 안 좋으면 씹기 힘든 음식
PORK_WORDS = r"돼지|삼겹|오겹|목살|순대|족발|보쌈|감자탕|뼈해장|머리고기|돈가스|돈까스|탕수육|제육"
# 가게 이름이나 대표 메뉴에서 해산물이 보이는 말. 짬뽕·삼선은 해물이 들어간다
FISH_WORDS = (r"해물|해산물|바지락|동죽|물총|조개|홍합|꼬막|전복|(?<!얼)굴(?!다리|림)|새우|오징어|낙지|[쭈주]꾸미|문어|해삼|꽃게|게장|대게|바다|짬뽕|삼선"
              r"|생선|고등어|갈치|동태|명태|북어|황태|코다리|아귀|아구|복어|장어|추어|미꾸라지|광어|우럭|회덮|물회|모[듬둠]\s*회|횟집|오뎅|어묵|멸치")
FISH_SAID = r"해산물|해물|생선|조개|새우|갑각류|갑각|(?<![가-힣])[굴게](?=\s|[을를은는도이])|바지락|오징어|낙지|홍합|shellfish|shrimp|seafood"
ALLERGY = r"알레르기|알러지|알레지|allerg"
CAUTIONS = {
    "fish": "이름이나 대표 메뉴에 해산물이 보이는 집은 뺐는데, 다른 메뉴나 육수에 들어가는지까지는 몰라유. 가기 전에 꼭 전화로 물어봐 줘유.",
    "pork": "돼지고기가 주메뉴인 집은 뺐는데, 다른 메뉴나 육수에 들어가는지까지는 몰라유. 가기 전에 꼭 물어봐 줘유.",
    "veg": "육수나 양념에 고기·생선이 들어가는지는 몰라유. 가기 전에 꼭 물어봐 줘유.",
    "allergy": "알레르기 재료가 들어가는지는 제가 확인을 못 해유. 가기 전에 꼭 전화로 물어봐 줘유.",
    "soft": "씹기 힘든 음식이 주메뉴인 집은 뺐는데, 얼마나 부드러운지까지는 몰라유.",
    "salt": "간이 얼마나 센지는 제가 몰라유. 주문할 때 싱겁게 해 달라고 말해 봐유.",
    "train": "기차나 버스 시간에 맞을지는 대기 줄에 따라 달라유. 역까지 가는 시간도 빼 놔유.",
    "info": "주차나 룸, 예약 같은 건 제가 확인을 못 해유. 가기 전에 전화로 물어봐 줘유.",
    "step": "계단이나 문턱이 있는지는 몰라유. 가기 전에 전화로 물어봐 줘유.",
}
NO = r"못|안\s|안되|안돼|빼|말고|싫|제외|없는|금지"


def cautions(message):
    """이 말에서 확인해 줄 수 없는 조건 찾기."""
    found = []
    if re.search(rf"(돼지|pork).{{0,10}}({NO})|(no|not|don'?t|can'?t|without)\b.{{0,15}}pork|할랄|halal", message, re.I):
        found.append("pork")
    if re.search(r"채식|비건|vegan|vegetarian", message, re.I):
        found.append("veg")
    if re.search(rf"({FISH_SAID}).{{0,12}}({ALLERGY}|못\s*(먹|드))|({ALLERGY}).{{0,12}}({FISH_SAID})", message, re.I):
        found.append("fish")
    elif re.search(ALLERGY, message, re.I):
        found.append("allergy")
    if re.search(r"(?<![가-힣])(이|이빨|치아)(가|는)?\s*(좀\s*|많이\s*)?(안\s*좋|약하|아프|시리|없으)|틀니|임플란트|부드러운\s*(거|걸|음식|것)|(?<![가-힣])이\S?\s*(뽑|뺐)|씹는\s*(거|것|게)|씹기", message):
        found.append("soft")
    if re.search(r"(안|덜)\s*짠|짠\s*(거|것|건|음식).{0,6}(" + NO + r")|싱거운|저염|당뇨|고혈압", message):
        found.append("salt")
    if re.search(r"(기차|열차|KTX|SRT|버스|비행기)", message, re.I) and re.search(r"(시간|분)\s*(반\s*)?(뒤|후|남|안에)", message):
        found.append("train")
    if re.search(r"휠체어|유모차|목발|wheelchair|(계단|문턱).{0,8}(못|없|힘들)", message, re.I):
        found.append("step")
    if re.search(f"{NO_DATA}|{PARKING}", message):
        found.append("info")
    return found


def named_shop(message, rows):
    """"태화장은 어때", "별난집 알아?"처럼 이름을 대고 물은 노포. 이름이 장소로 쓰였으면("성심당 근처") None."""
    flat = message.replace(" ", "")
    hits = [r for r in rows if len(r["name"]) >= 3 and r["name"].replace(" ", "") in flat]
    if not hits:
        return None
    shop = max(hits, key=lambda r: len(r["name"]))
    rest = flat.split(shop["name"].replace(" ", ""), 1)[1]
    if re.match(r"(근처|옆|앞|주변|쪽|에서|부터|까지|들)", rest) or re.match(r"(이?랑|하고|과|와).*(중에|어디)", rest):
        return None
    return shop if re.fullmatch(r"[은는이가요!?.~]*", rest) or re.search(r"알아\S?\?|알아$|어때|어떤|얼마|가격|메뉴|몇시|영업|왜|별점|주차|있어|있나|\?", rest) else None


def about(r):
    """가게 한 줄 소개. DB 에 있는 것만."""
    good = [w for w, ok in (("착한가격업소", r["is_good_price"]), ("모범음식점", r["is_model_restaurant"]), ("식품안심업소", r["is_food_safe"])) if ok]
    return ", ".join([r["dong"] or r["district"], r["menu_keyword"] or r["category"], f"인허가 {r['license_date'].year}년", *good])


def dishes(shops):
    """집마다 파는 메뉴 세 가지까지."""
    def names(r):
        menus = sorted(r["menus"] or [], key=lambda m: not m["is_main"])
        return ", ".join(m["name"] for m in menus[:3]) or r["menu_keyword"] or "메뉴 정보가 없어유"
    return " / ".join(f"{r['name']}: {names(r)}" for r in shops)


def sells_pork(row):
    """가게 이름이나 대표 메뉴에 돼지고기가 보이나. '국밥'이 소머리국밥인지 순대국밥인지는 이렇게 봐야 안다."""
    menus = row.get("menus") or []
    main = [m["name"] for m in menus if m["is_main"]] or [m["name"] for m in menus[:3]]
    return re.search(PORK_WORDS, " ".join([row["name"], *main])) is not None


def sells_fish(row):
    """가게 이름이나 대표 메뉴, 착한가격 메뉴에 해산물이 보이나. '칼국수'가 바지락칼국수인지는 이렇게 봐야 안다."""
    menus = row.get("menus") or []
    main = [m["name"] for m in menus if m["is_main"]] or [m["name"] for m in menus[:3]]
    return re.search(FISH_WORDS, " ".join([row["name"], row.get("good_price_menu") or "", *main])) is not None


def answer(message, shops, picked, total, pop):
    """답할 말. 여기서 답할 말이 아니면 None.
    shops: 방금 추천한 집(DB 행), picked: "두 번째"처럼 짚은 순서(0부터) 또는 None, total: 전체 노포 수, pop: 별점·찜."""
    def has(pattern):
        return re.search(pattern, message, re.I) is not None

    if has(THANKS) and len(message) <= 20:
        return "뭘유. 맛있게 드시고, 또 배고프면 불러 줘유."
    if re.fullmatch(BYE, message):
        return "알겠어유. 생각나면 언제든 또 불러 줘유."
    if has(r"(너|넌|너는|달수|당신).{0,8}(사람|로봇|봇이|AI|에이아이|누구|정체)"):
        return "저는 사람이 아니라 대전 노포 찾아 주는 AI 수달, 달수예유."
    if has(r"노포(가|란|는|라는\s*게)?\s*(뭐|뭔|무슨|무엇)"):
        return "오래된 가게를 노포라고 해유. 저는 대전에서 인허가 받은 지 30년 넘은 집만 알려 드려유."
    if has(r"몇\s*(군데|곳|개)"):
        return f"제가 아는 대전 노포는 {total}곳이에유. 동네나 먹고 싶은 걸 말해 주면 골라 드릴게유."

    if shops and len(message) <= 15 and has(r"빨리|급해|급한|배고"):
        return f"급하시면 {shops[0]['name']}부터 가 봐유. 카드에 있는 '길찾기'를 누르면 가는 길이 바로 나와유."

    route = has(r"어떻게\s*가|가는\s*(길|법|방법)|길\s*(찾|알려|안내)|몇\s*번\s*버스|버스\s*(뭐|몇)|directions?")
    hours = has(r"영업\s*시간|몇\s*시.{0,6}(열|닫|문|영업|까지)|언제.{0,4}(열|닫|쉬)|쉬는\s*날|휴무|정기\s*휴|열려\s*있|문\s*열었")
    parking = has(PARKING)
    if has(r"광고|협찬|돈\s*받"):
        return "광고 아니에유. 인허가 기록이랑 착한가격·위생 인증 같은 자료를 보고 골라유."
    if has(r"맛있.{0,6}(맞|확실|보장)|맛\s*(은|이)?\s*(보장|있어\?|있나|어때)"):
        return "맛은 사람마다 달라서 장담은 못 해유. 대신 30년 넘게 장사한 집만 골라 드려유."
    best = has(r"차이|비교|어디가\s*(제일|더|젤|낫|나아|좋)|뭐가\s*(나아|낫|달라|다른)")
    clean = has(r"위생.{0,8}(맞|받|인증|등급|어때|괜찮)")
    closed = has(r"닫았|닫으면|닫혔|폐업|망했|없어졌")
    choose = has(CHOOSE)
    phone = has(r"전화\s*번호|연락처|전화\s*좀")
    why = has(r"왜.{0,8}(추천|골랐|고른|[이그]\s*집|여기|거기)|근거")
    old = has(r"인허가|언제\s*(생겼|생긴|열었|개업|부터)|몇\s*년\s*(됐|된|되)")
    stars = has(r"별점|평점|후기|리뷰")
    price = has(PRICE)
    oldest = has(r"(그|이|셋|둘|집)\s*중.{0,8}오래|(제일|가장|젤)\s*오래된\s*(집|데|곳)(은|이)?\s*\?|oldest") or (shops and has(r"(제일|가장)\s*오래된\s*\S{1,3}\s*(어디|뭐|어느)") and not has(r"대전"))
    more = has(r"자세히|자세한|더\s*알려|설명해|어떤\s*(집|곳|데)(이|야|인|예)|주소")
    famous = has(r"(뭐|뭘|뭐가|무슨\s*\S+)\s*(유명|잘\s*해|잘하|시켜|시키)|대표\s*메뉴|유명한\s*(거|게|메뉴)|뭐\s*(파|팔)|메뉴\S*\s*(뭐|뭘|알려|보여|어떤)|famous|special(ty|ity)")
    where = shops and has(r"어느\s*(동네|동|구)|무슨\s*동|어디에?\s*(있어|있는|야|예요|에유)|(거기|그\s*집|번째)\S*.{0,4}(어디|워디)")
    dropped = has(r"왜\s*(뺐|빠졌|없어|안\s*(나|보))")
    if dropped and shops:
        return "조건을 바꿔 다시 고르면서 빠졌어유. 다시 보고 싶으면 '아까 추천한 데 다시 보여 줘'라고 해 봐유."
    if has(r"볼\s*거|볼거리|구경할") and shops:
        return "'코스도 짜 줘'라고 하면 그 집이랑 근처 볼거리를 묶어서 보여 드릴게유."
    if not (famous or where or route or hours or parking or phone or why or old or oldest or best or clean or closed or choose or stars or price or more or has(NO_DATA)):
        return None
    if not shops:
        return NO_SHOPS
    if oldest:
        r = min(shops, key=lambda r: r["license_date"])
        return f"그중에는 {r['name']}이 제일 오래됐어유. 인허가 {r['license_date'].year}년이에유."
    if best:
        return " / ".join(f"{r['name']}: {about(r)}" for r in shops) + ". 어디가 더 낫다고는 못 하겠고, 마음 가는 데로 가시면 돼유."
    if picked is not None and picked >= len(shops):
        return f"방금은 {len(shops)}곳만 보여 드렸어유. 몇 번째 집인지 다시 말해 줘유."
    if picked is not None:
        shops = [shops[picked]]

    if famous:
        return f"맛은 장담 못 하지만, 이런 걸 팔아유. {dishes(shops)}."
    if where:
        return " / ".join(f"{r['name']}: {r['district']} {r['dong'] or ''}".strip() for r in shops) + ". 자세한 위치는 카드의 '길찾기'에 있어유."

    def each(fact):
        return " / ".join(f"{r['name']}: {fact(r)}" for r in shops)

    def menu(r):
        priced = [m for m in r["menus"] or [] if m["price"]]
        top = [m for m in priced if m["is_main"]][:2] or priced[:2]
        return ", ".join(f"{m['name']} {m['price']:,}원" for m in top) or "가격 정보가 없어유"

    def rating(r):
        p = pop.get(r["id"]) or {}
        return f"{p['avg']:.1f}점 ({p['reviews']}명)" if p.get("avg") is not None else "아직 없어유"

    if price and hours:  # "가격이랑 쉬는 날 알려줘"
        return " ".join(answer(q, shops, None, total, pop) for q in ("가격 알려줘", "영업시간"))
    if price and not any(m["price"] for r in shops for m in r["menus"] or []):
        return "가격 정보는 제가 안 가지고 있어유. 카드의 '자세히'에서 '지도'를 누르면 볼 수 있어유."
    if price:
        return f"{each(menu)}. 지금은 가격이 바뀌었을 수 있어유. 다른 메뉴는 카드의 '자세히'에 있어유."
    if choose:
        return "좋아유. 카드에 있는 '길찾기'를 누르면 가는 길이 바로 나와유. 맛있게 드시고 와유."
    if clean:
        return each(lambda r: "대전시 모범음식점" if r["is_model_restaurant"] else "식품안심업소" if r["is_food_safe"] else "위생 인증 기록이 없어유") + "."
    if closed and not hours:
        return "영업하는 걸로 확인된 집만 알려 드리는데, 갑자기 쉬는 날은 몰라유. 가기 전에 전화 한번 해 봐유."
    if route:
        return "카드에 있는 '길찾기'를 누르면 가는 길이 바로 나와유."
    if hours and not any(r["open_hours"] for r in shops):
        return "영업시간은 카드의 '자세히'에서 '지도'를 누르면 볼 수 있어유."
    if hours:
        return f"{each(lambda r: r['open_hours'] or '영업시간 정보가 없어유')}. 바뀔 수 있으니 가기 전에 한번 확인해 봐유."
    if old:
        return each(lambda r: f"인허가 {r['license_date'].year}년") + ". 인허가 날짜 기준이라 실제로 문을 연 해와 다를 수 있어유."
    if stars:
        return f"우리 앱에 모인 별점이에유. {each(rating)}."
    if why:
        one = f"{shops[0]['name']}: {about(shops[0])}. " if len(shops) == 1 else ""
        return one + "거리, 착한가격, 위생 인증, 업력 같은 기록을 보고 골랐어유. 집마다 고른 이유는 카드에 적어 놨어유."
    if phone:
        return "전화번호는 제가 안 가지고 있어유. 카드의 '자세히'에서 '지도'를 누르면 볼 수 있어유."
    if parking and any(r["parking"] for r in shops):
        return each(lambda r: r["parking"] or "주차 정보가 없어유") + ". 가기 전에 한번 확인해 봐유."
    if parking or has(NO_DATA):
        return "그건 제가 몰라유. 카드의 '자세히'에서 '지도'를 누르면 전화번호가 있으니 한번 물어봐 줘유."
    return "카드의 '자세히'를 누르면 메뉴랑 가격, 주소까지 다 나와유."
