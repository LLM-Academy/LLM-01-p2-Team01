"""노포마다 카카오맵 장소 ID(kakao_place_id)를 찾는다.

카카오 로컬 '키워드로 장소 검색'으로 노포 좌표 주변에서 업소명을 찾고,
이름·거리로 같은 가게인지 판정한다.

입력: pipeline/data/대전_노포_정제.csv
출력:
  pipeline/data/대전_노포_카카오ID.csv   노포ID, kakao_place_id, 매칭 (적재용. 카카오 데이터는 ID만 저장)
  <out_dir>/검수표_카카오매칭.csv        카카오 쪽 이름·분류·주소·거리 (사람 검수용, 저장소에 올리지 않음)

매칭: 일치(이름 같음·150m 안, 또는 지점명만 다른 같은 이름·30m 안)
      / 확인필요(이름이 일부만 같거나 거리 멂) / 없음(주변에 후보 없음)
→ 확인필요·없음은 폐업·이전·상호 변경일 수 있어 사람이 카카오맵에서 확인한다.

실행: KAKAO_REST_API_KEY 환경변수 또는 저장소 루트 .env
  python pipeline/match_kakao.py <검수표를 둘 폴더>
"""
import csv
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOPO_CSV = HERE / "data" / "대전_노포_정제.csv"
OUT_ID = HERE / "data" / "대전_노포_카카오ID.csv"
URL = "https://dapi.kakao.com/v2/local/search/keyword.json"


def api_key():
    key = os.environ.get("KAKAO_REST_API_KEY")
    env = HERE.parent / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("KAKAO_REST_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        sys.exit("KAKAO_REST_API_KEY 가 없습니다.")
    return key


def norm(name):
    name = re.sub(r"\(.*?\)|\[.*?\]", "", name)
    name = re.sub(r"주식회사|\(주\)|본점|대전점|식당|음식점|\s", "", name)
    return name.lower()


def dist_m(lat1, lng1, lat2, lng2):
    dy = (lat2 - lat1) * 111_000
    dx = (lng2 - lng1) * 111_000 * math.cos(math.radians(lat1))
    return math.hypot(dx, dy)


def search(key, query, lat, lng, radius):
    q = {"query": query, "x": lng, "y": lat, "radius": radius, "sort": "distance", "size": 15}
    req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "KakaoAK " + key})
    for attempt in range(3):
        try:
            return json.load(urllib.request.urlopen(req, timeout=15))["documents"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:  # 너무 빠르면 잠깐 쉬고 다시
                time.sleep(2)
                continue
            raise


def best(nopo, docs):
    lat, lng = float(nopo["위도"]), float(nopo["경도"])
    me = norm(nopo["업소명"])
    scored = []
    for d in docs:
        if not d["category_name"].startswith(("음식점", "카페")):
            continue
        other = norm(d["place_name"])
        if me == other:
            sim = 1.0
        elif (len(me) >= 2 and other.startswith(me)) or (len(other) >= 3 and me.startswith(other)) \
                or (len(me) >= 3 and other.endswith(me)):
            sim = 0.95  # '황궁쟁반짜장' ↔ '황궁쟁반짜장 용운점', '할매숯골냉면' ↔ '할매숯골'
        else:
            sim = min(SequenceMatcher(None, me, other).ratio(), 0.9)
        dist = dist_m(lat, lng, float(d["y"]), float(d["x"]))
        scored.append((sim, -dist, d, dist))
    if not scored:
        return None, None, 0
    sim, _, d, dist = max(scored, key=lambda s: (s[0], s[1]))
    return d, dist, sim


def judge(dist, sim):
    if dist is None:
        return "없음"
    if (sim == 1.0 and dist <= 150) or (sim >= 0.95 and dist <= 30):
        return "일치"  # 이름이 같거나, 지점명만 붙은 같은 이름이 바로 그 자리에 있음
    return "확인필요"


def main(review_dir):
    key = api_key()
    rows = list(csv.DictReader(open(NOPO_CSV, encoding="utf-8-sig")))
    ids, review = [], []
    for i, r in enumerate(rows, 1):
        lat, lng = float(r["위도"]), float(r["경도"])
        d, dist, sim = best(r, search(key, r["업소명"], lat, lng, 500))
        if d is None or sim < 0.95:  # 이름이 안 맞으면 반경을 2km로 넓혀 한 번 더 (이전한 가게)
            d2, dist2, sim2 = best(r, search(key, r["업소명"], lat, lng, 2000))
            if d2 is not None and (d is None or (sim2, -dist2) > (sim, -dist)):
                d, dist, sim = d2, dist2, sim2
        short = norm(r["업소명"])
        if d is None and short and short != r["업소명"].lower():  # '○○식당' → '○○' 로 한 번 더
            d, dist, sim = best(r, search(key, short, lat, lng, 500))
        status = judge(dist, sim)
        ids.append({"노포ID": r["노포ID"], "kakao_place_id": d["id"] if status == "일치" else "",
                    "매칭": status})
        review.append({
            "노포ID": r["노포ID"], "업소명": r["업소명"], "구": r["구"], "주소": r["주소"], "매칭": status,
            "카카오이름": d["place_name"] if d else "", "카카오분류": d["category_name"] if d else "",
            "카카오주소": (d["road_address_name"] or d["address_name"]) if d else "",
            "거리(m)": round(dist) if dist is not None else "", "이름유사도": round(sim, 2),
            "카카오맵": d["place_url"] if d else
            "https://map.kakao.com/?q=" + urllib.parse.quote(f"{r['업소명']} {r['구']}"),
            "kakao_place_id": d["id"] if d else "",
        })
        if i % 50 == 0:
            print(f"{i}/{len(rows)}")
        time.sleep(0.1)

    with open(OUT_ID, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ids[0]))
        w.writeheader()
        w.writerows(ids)
    order = {"없음": 0, "확인필요": 1, "일치": 2}
    review.sort(key=lambda x: order[x["매칭"]])
    with open(Path(review_dir) / "검수표_카카오매칭.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review[0]))
        w.writeheader()
        w.writerows(review)
    for s in ("일치", "확인필요", "없음"):
        print(s, sum(x["매칭"] == s for x in ids))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
