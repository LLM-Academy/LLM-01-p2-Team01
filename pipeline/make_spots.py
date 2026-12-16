"""코스에서 들르는 볼거리(frontend/src/mocks/spots.json)를 공공 출처로 만든다. 카카오 검색 결과는 저장할 수 없어 쓰지 않는다.

입력 (용량 때문에 저장소에 없음)
  TourAPI 목록   KorService2 areaBasedList2, lDongRegnCd=30, contentTypeId 12·14·28·38
  OSM 목록       Overpass: 이름 있는 공원·박물관·미술관·영화관·시장 (out center tags)
  전통시장       전국전통시장표준데이터.csv
  국가유산       대전_국가유산목록.csv
출력: spots.json. 이름(n)은 저장한 코스가 찾는 열쇠라 바꾸지 않는다. s 는 출처, m 은 동네 공원처럼 작은 곳
(근처에 들를 곳이 2곳 미만일 때만 쓴다: make_walks.py). 만든 뒤 make_walks.py 를 다시 돌린다.
실행: python pipeline/make_spots.py <tour.json> <osm.json> <시장.csv> <국가유산.csv>
"""
import csv
import json
import math
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "frontend" / "src" / "mocks" / "spots.json"
TOUR, OSM, MARKET, HERITAGE = "TourAPI", "OpenStreetMap", "전통시장표준데이터", "국가유산청"

# 코스에 나오는 이름 → (출처의 이름, 설명). 이름이 다르거나 설명을 따로 적을 곳만
FIXED = {
    "성심당 본점": (OSM, "성심당", "빵집"),
    "으능정이 문화의거리": (TOUR, "으능정이문화의거리", "거리 구경"),
    "대전근현대사전시관 (옛 충남도청)": (TOUR, "대전근현대사전시관", "전시"),
    "목척교·대전천 산책길": (OSM, "목척교", "산책"),
    "대전 중앙시장": (TOUR, "대전 중앙시장", "시장 구경"),
    "중앙시장 한복거리": (MARKET, "중앙메가프라자", "거리 구경"),
    "테미오래": (TOUR, "테미오래", "옛 관사촌 산책"),
    "소제동 카페거리": (TOUR, "철도관사촌(솔랑시울길)", "옛 관사촌·카페 거리"),
    "대전시립미술관 창작센터": (OSM, "대전창작센터", "미술관"),
    "주교좌 대흥동성당": (OSM, "대흥동성당", "근대 건축 구경"),
    "대전아트시네마": (OSM, "대전아트시네마", "예술영화관"),
    "꿈돌이하우스": (TOUR, "꿈돌이 하우스", "전시"),
    "보문산공원": (TOUR, "보문산 행복 숲 둘레길", "산책"),
    "태평시장": (MARKET, "태평전통시장", "시장 구경"),
    "유천시장": (MARKET, "유천전통시장", "시장 구경"),
    "용두시장": (MARKET, "용두전통시장", "시장 구경"),
    "한밭도서관": (TOUR, "대전한밭도서관", "도서관"),
    "대동하늘공원": (TOUR, "대동하늘공원", "전망"),
    "대동벽화마을": (TOUR, "대동벽화마을", "골목 산책"),
    "우암사적공원": (TOUR, "우암사적공원", "사적 산책"),
    "문충사": (TOUR, "문충사", "사당 구경"),
    "갈마문화공원": (TOUR, "갈마공원", "산책"),
    "둔산선사유적지": (TOUR, "둔산선사유적지", "유적"),
    "이응노미술관": (TOUR, "이응노 미술관", "미술관"),
    "유성온천 족욕체험장": (TOUR, "유성 족욕체험장", "족욕"),
    "유성시장": (TOUR, "유성장", "5일장 (4·9일)"),
    "전민동 엑스포공원": (OSM, "엑스포근린공원", "산책"),
    "숭현서원": (TOUR, "숭현서원지", "서원 구경"),
    "국립대전현충원": (TOUR, "국립 대전 현충원", "산책"),
    "동춘당공원": (TOUR, "대전 회덕 동춘당", "고택 산책"),
    "중리전통시장": (MARKET, "중리시장", "시장 구경"),
    "오정동 선교사촌": (HERITAGE, "오정동선교사촌", "근대 건축 구경"),
    "오정농수산물도매시장": (TOUR, "오정농수산물도매시장", "시장 구경"),
    "중촌시민공원": (OSM, "중촌시민공원", "산책"),
    "신흥문화공원": (OSM, "신흥문화공원", "산책"),
    "판암근린공원": (OSM, "판암근린공원", "산책"),
    "용전근린공원": (OSM, "용전근린공원", "산책"),
    "대전시립미술관": (TOUR, "대전시립미술관", "미술관"),
    "법동시장": (OSM, "법동전통시장", "시장 구경"),
    "진잠향교": (OSM, "진잠향교", "향교 구경"),
    "한화생명 볼파크": (TOUR, "대전 한화생명 볼파크", "야구장"),
}
# TourAPI 관광지·문화시설 중 코스에서 들르기에 안 맞는 곳 (사무실, 연구소, 넓은 구역, 걷는 길에서 100m 넘게 떨어진 곳)
SKIP = r"MBC|연수원|발명교육|연구원$|컨벤션|디즈니|펫터|홍보관|관광특구|온천지구|청소년문화센터|학생교육|묘소|노고산|백골산성|솔로몬|반려동물|꿀잼|동광장|트래블라운지|어린이회관|소제동$|보문산$|문화예술의거리|둘레길|행복 숲|자연휴양림|갑천$|대청호$|회의|기념관$|자연마당|잔디광장|시민광장|유허비|정려각|초연물외|느티나무|군락지|석장승|수운교|스카이로드|벚꽃길|방동저수지|상소동|세천유원지|정심화|성지관"
# 중앙시장 안의 상가들은 "대전 중앙시장" 하나로 본다
MARKET_SKIP = r"^(정원|신중앙|중앙|자유|대전상가|대전도매|전통중앙)"
MINOR = r"문화원|문예회관|도서관|소공원|어린이공원|마치광장|아름드리|우송|성지관|정심화|노천극장"
OSM_SKIP = r"^(광장|쉼터|놀이터|소공원|연원|유수지|캠핑장|공원|중앙공원|분수 공원|시간 공원|계산 공원|다정공원)$|단지|아파트|비발디|호반|정원$|앞 마당|우송|중정원|잔디$|동산$|기념|통계청|여가녹지|경기장$|장비|과수랜드|호국|^[A-Za-z]|^어린이 ?공원$|공원길$|보훈미래관|불교전시관|쌈지|동상|숲의공원B|덜레기|복용도시|예정|표지석|공중|작은도서관"


def key(s):
    return re.sub(r"[^가-힣0-9A-Za-z]|^대전(광역시)?|전통", "", s)


def note(name):
    for pattern, text in ((r"시장|상가", "시장 구경"), (r"미술관|갤러리|화랑", "미술관"), (r"박물관", "박물관"), (r"도서관", "도서관"),
                          (r"과학관|천문대", "과학관"), (r"향교", "향교 구경"), (r"서원", "서원 구경"), (r"시네마|CGV|메가박스|씨네", "영화관"), (r"전망대|대청댐|정상", "전망"), (r"마애", "유적"), (r"마당|광장", "산책"),
                          (r"사\(대전\)$|비래사|복전암|내원사|신흥사|용화사|자광사|광수사", "절 구경"), (r"사당|숭절사|취백정|당$|루$|각$|재$|종가|생가|정사$", "옛집 구경"),
                          (r"예술|국악|문화원|문화관|문예|전시|문학관|나래관|헤레디움|전수|체험|생태관|통일관|효문화|아트|넥스페리움|센터", "전시·문화"), (r"거리", "거리 구경"),
                          (r"아쿠아|오월드", "동물 구경"), (r"유적", "유적")):
        if re.search(pattern, name):
            return text
    return "산책"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    tour_f, osm_f, market_f, heritage_f = sys.argv[1:5]
    src = {TOUR: [], OSM: [], MARKET: [], HERITAGE: []}
    for x in json.load(open(tour_f, encoding="utf-8")):
        if x["mapy"]:
            src[TOUR].append((x["title"], float(x["mapy"]), float(x["mapx"]), x["contenttypeid"]))
    for e in json.load(open(osm_f, encoding="utf-8"))["elements"]:
        t, c = e["tags"], e.get("center") or e
        kind = next(t[k] for k in ("tourism", "leisure", "historic", "amenity", "shop") if k in t)
        src[OSM].append((t["name"], c["lat"], c["lon"], kind))
    for x in csv.DictReader(open(market_f, encoding="utf-8-sig")):
        if "대전광역시" in (x["소재지도로명주소"] or x["소재지지번주소"]):
            src[MARKET].append((x["시장명"], float(x["위도"]), float(x["경도"]), "market"))
    for x in csv.DictReader(open(heritage_f, encoding="utf-8-sig")):
        if x["위도"] and float(x["위도"]):
            src[HERITAGE].append((x["명칭"], float(x["위도"]), float(x["경도"]), "heritage"))

    out = []

    def add(name, lat, lng, source, text, minor=False, force=False):
        """같은 곳(이름이 비슷하고 400m 안, 또는 30m 안)은 먼저 넣은 것만 남긴다. 화면이 이름으로 찾으므로 같은 이름은 하나만 둔다."""
        name = re.sub(r"\s*\([^)]*[A-Za-z][^)]*\)", "", name)
        for s in [] if force else out:
            d = math.hypot((s["lat"] - lat) * 111195, (s["lng"] - lng) * 89560)
            a, b = key(s["n"]), key(name)
            if name == s["n"] or d < 30 or (d < 400 and a and b and (a in b or b in a)):
                return
        out.append({"n": name, "t": "cafe" if text == "빵집" else "play", "c": text, "lat": round(lat, 5), "lng": round(lng, 5), "s": source, **({"m": 1} if minor else {})})

    for name, (source, theirs, text) in FIXED.items():
        hit = [x for x in src[source] if x[0] == theirs]
        assert hit, f"{source}에 '{theirs}'가 없음"
        add(name, hit[0][1], hit[0][2], source, text, force=True)
    for name, lat, lng, _ in src[MARKET]:
        if not re.search(MARKET_SKIP, name):
            add(name, lat, lng, MARKET, note(name))
    tour = [x for x in src[TOUR] if x[3] in ("12", "14") and not re.search(SKIP, x[0])]
    for name, lat, lng, _ in sorted(tour, key=lambda x: bool(re.search(MINOR, x[0]))):
        add(name.removesuffix("(대전)"), lat, lng, TOUR, note(name), bool(re.search(MINOR, name)))
    for name, lat, lng, kind in src[OSM]:
        if kind in ("museum", "gallery") and not re.search(OSM_SKIP, name):
            add(name, lat, lng, OSM, note(name))
    # 동네 공원·도서관·영화관: 작은 곳으로만
    for name, lat, lng, kind in src[OSM]:
        small = kind == "park" or (kind == "library" and re.search(r"(가수원|가오|갈마|관평|구암|구즉|노은|안산|둔산|산성|석봉|송촌|신탄진|용운|월평|유성|진잠|판암|동대전)\S*도서관", name)) \
            or (kind == "cinema" and re.search(r"CGV|메가박스|롯데", name))
        if small and not re.search(OSM_SKIP, name):
            add(name, lat, lng, OSM, note(name), True)

    OUT.write_text("[\n" + ",\n".join("  " + json.dumps(s, ensure_ascii=False) for s in out) + "\n]\n", encoding="utf-8", newline="\n")
    print(len(out), "곳 (작은 곳", sum("m" in s for s in out), ")")


if __name__ == "__main__":
    main()
