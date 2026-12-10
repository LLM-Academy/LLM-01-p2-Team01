"""공공데이터로 노포 정보 보강 → 대전_노포_보강.csv
- 착한가격업소 (행정안전부, 2026.9.30 기준 CSV): 도로명주소 같고 이름 비슷(0.9 이상)
- 모범음식점 (행정안전부 모범음식점정보 API, 매일 갱신): 인허가 관리번호(MNG_NO)가 노포ID와 같음. 지정 취소 안 됐고 영업 중인 것만
- 소진공 상가정보 2026: 같은 도로명주소 또는 30m 안, 이름 비슷(0.9 이상)한 음식점의 업종 소분류 (메뉴가 없는 가게의 대신)
- 식품안심업소(구 위생등급, 식약처 식품안전나라 C004, 2026.12.10 받음): 도로명주소 같고 이름 비슷(0.9 이상). 지정 기간 안, 취소·폐업 아닌 것만
- TourAPI 음식점 (한국관광공사 KorService2, lDongRegnCd=30): 60m 이내, 이름 비슷(0.9 이상)
사용: python make_enrich.py
"""
import gzip, io, json, math, re
from difflib import SequenceMatcher
import pandas as pd

NOPO = "대전_노포_정제.csv"
GOOD = "원본데이터/착한가격업소/행정안전부_착한가격업소_현황_20260930.csv"
MODEL = "원본데이터/모범음식점/대전_모범음식점.json"
SHOP = "원본데이터/상가정보_소진공/대전_상가정보_2026.csv"
TAGS = "대전_노포_태그.csv"
HYGIENE = "원본데이터/위생등급/C004.csv.gz"
TOUR_LIST = "원본데이터/TourAPI/대전_음식점_목록.json"
TOUR_DETAIL = "원본데이터/TourAPI/노포_매칭_상세.json"
OUT = "대전_노포_보강.csv"
SKIP = {"3650000-101-1995-00132"}  # 광천식당2: 옆 건물 광천식당과 같은 TourAPI 항목에 붙지 않게

def norm(s):
    return re.sub(r"\(.*?\)|\s|식당$|본점$|대전|[^가-힣A-Za-z0-9]", "", s)

def sim(a, b):
    a, b = norm(a), norm(b)
    if a == b: return 1.0
    if a and b and (a in b or b in a): return 0.95
    return SequenceMatcher(None, a, b).ratio()

def road(a):
    a = re.sub(r"\(.*?\)", "", a)
    m = re.search(r"([가-힣0-9]+(?:로|길)(?:\s*[0-9]+번?길)?)\s*(?:지하\s*)?([0-9]+(?:-[0-9]+)?)", a)
    return (re.sub(r"\s", "", m.group(1)), m.group(2)) if m else None

def dist(a, b, c, d):
    p = math.radians
    return 2 * 6371000 * math.asin(math.sqrt(math.sin(p(c - a) / 2) ** 2 + math.cos(p(a)) * math.cos(p(c)) * math.sin(p(d - b) / 2) ** 2))

def near(shops, la, lo, m=30):
    box = shops[(abs(shops["_lat"] - la) < 0.0004) & (abs(shops["_lng"] - lo) < 0.0005)]
    return [r for _, r in box.iterrows() if dist(la, lo, r["_lat"], r["_lng"]) <= m]

def clean(s):
    s = re.sub(r"<br\s*/?>", " / ", s or "")
    return re.sub(r"\s+", " ", s).strip(" -/")

def main():
    b = pd.read_csv(NOPO, dtype=str, keep_default_na=False)
    g = pd.read_csv(GOOD, dtype=str, keep_default_na=False)
    g = g[g["시도"].str.contains("대전")]
    by_road = {}
    for _, r in g.iterrows():
        by_road.setdefault(road(r["주소"]), []).append(r)
    tour = [t for t in json.load(open(TOUR_LIST, encoding="utf-8")) if t["mapy"]]
    model = {m["MNG_NO"]: m for m in json.load(open(MODEL, encoding="utf-8"))
             if not m["DSGN_RTRCN_YMD"] and m["SALS_STTS_NM"] == "영업"}
    shops = pd.read_csv(SHOP, dtype=str, keep_default_na=False)
    shops = shops[(shops["상권업종대분류명"] == "음식") & (shops["위도"] != "")].copy()
    shops["_lat"] = shops["위도"].astype(float); shops["_lng"] = shops["경도"].astype(float)
    shop_road = {}
    for _, r in shops.iterrows():
        shop_road.setdefault(road(r["도로명주소"]), []).append(r)
    today = pd.Timestamp.today().strftime("%Y%m%d")
    h = pd.read_csv(io.StringIO(gzip.open(HYGIENE).read().decode("utf-8-sig")), dtype=str, keep_default_na=False)
    h = h[h["ADDR"].str.startswith("대전") & (h["ASGN_CANCEL_YMD"] == "") & (h["CLSBIZ_DVS_CD_NM"] == "정상") & (h["ASGN_TO"] >= today)]
    hy_road = {}
    for _, r in h.iterrows():
        hy_road.setdefault(road(r["ADDR"]), []).append(r)
    menu_kw = dict(pd.read_csv(TAGS, dtype=str, keep_default_na=False)[["노포ID", "메뉴키워드"]].values)
    detail = {d["contentid"]: d for d in json.load(open(TOUR_DETAIL, encoding="utf-8"))}

    rows = []
    for _, x in b.iterrows():
        row = {"노포ID": x["노포ID"], "업소명": x["업소명"]}
        # 착한가격업소
        k = road(x["주소"])
        cand = [(sim(x["업소명"], r["업소명"]), r) for r in by_road.get(k, [])] if k else []
        cand = [c for c in cand if c[0] >= 0.9]
        if cand:
            r = max(cand, key=lambda c: c[0])[1]
            menus = [f'{r[f"메뉴{i}"].strip()} {int(float(r[f"가격{i}"])):,}원'
                     for i in range(1, 5) if r[f"메뉴{i}"].strip() and r[f"가격{i}"].strip()]
            row.update(착한가격업소="Y", 착한가격메뉴=" / ".join(menus))
        # 상가정보 2026 업종
        la, lo = float(x["위도"]), float(x["경도"])
        cand = list(shop_road.get(road(x["주소"]), [])) if road(x["주소"]) else []
        cand += [r for r in near(shops, la, lo)]
        cand = [(sim(x["업소명"], r["상호명"]), r) for r in cand]
        cand = [c for c in cand if c[0] >= 0.9]
        if cand:
            row["업종_상가정보"] = max(cand, key=lambda c: c[0])[1]["상권업종소분류명"]
        # 식품안심업소
        k = road(x["주소"])
        cand = [(sim(x["업소명"], r["BSSH_NM"]), r) for r in hy_road.get(k, [])] if k else []
        cand = [c for c in cand if c[0] >= 0.9]
        if cand:
            r = max(cand, key=lambda c: c[0])[1]
            row.update(식품안심업소="Y", 식품안심업소_기간=f'{r["ASGN_FROM"]}~{r["ASGN_TO"]}')
        # 모범음식점
        m = model.get(x["노포ID"])
        if m:
            row.update(모범음식점="Y", 모범음식점_지정일=m["DSGN_YMD"], 모범음식점_주된음식=m["PRINC_FD_KND"])
        # TourAPI
        if x["노포ID"] not in SKIP:
            la, lo = float(x["위도"]), float(x["경도"])
            best = None
            for t in tour:
                d = dist(la, lo, float(t["mapy"]), float(t["mapx"]))
                s = sim(x["업소명"], t["title"])
                if d <= 60 and s >= 0.9 and (best is None or (s, -d) > (best[0], -best[1])):
                    best = (s, d, t)
            if best and best[2]["contentid"] in detail:
                t = detail[best[2]["contentid"]]
                park = clean(t.get("parkingfood"))
                row.update(
                    tour_contentid=t["contentid"],
                    주차=("불가" if re.search(r"불가|없음", park) else "가능" if re.search(r"가능|있음", park) else ""),
                    주차_원문=park,
                    영업시간_관광공사=clean(t.get("opentimefood")),
                    쉬는날_관광공사=clean(t.get("restdatefood")),
                    대표메뉴_관광공사=clean(t.get("firstmenu")),
                    취급메뉴_관광공사=clean(t.get("treatmenu")),
                    포장=clean(t.get("packing")),
                    예약=clean(t.get("reservationfood")),
                )
        rows.append(row)
    for row in rows:
        kw = menu_kw.get(row["노포ID"], "")
        src = [("메뉴자료2021", kw), ("관광공사", row.get("대표메뉴_관광공사", "")),
               ("착한가격업소", (row.get("착한가격메뉴", "").split(" / ")[0].rsplit(" ", 1)[0])),
               ("모범음식점", row.get("모범음식점_주된음식", "")), ("업종", row.get("업종_상가정보", ""))]
        src = [(k, v) for k, v in src if v]
        if src:
            row["메뉴정보"], row["메뉴정보_출처"] = src[0][1], src[0][0]
    out = pd.DataFrame(rows)
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"{OUT}: {len(out)}곳 | 식품안심업소 {(out.get('식품안심업소')=='Y').sum()}곳 | 모범음식점 {(out.get('모범음식점')=='Y').sum()}곳 | 착한가격업소 {(out.get('착한가격업소')=='Y').sum()}곳 | "
          f"상가정보 업종 {out['업종_상가정보'].notna().sum()}곳 | 메뉴정보 {out['메뉴정보'].notna().sum()}곳 {out['메뉴정보_출처'].value_counts().to_dict()} | "
          f"TourAPI {out['tour_contentid'].notna().sum()}곳 (주차 가능 {(out['주차']=='가능').sum()}, 불가 {(out['주차']=='불가').sum()})")

if __name__ == "__main__":
    main()
