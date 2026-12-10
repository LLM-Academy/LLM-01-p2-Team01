"""노포마다 가까운 버스 정류장을 붙인다 (대전_노포_정제.csv를 그 자리에서 갱신).

Usage: python -I add_bus_stops.py <정제.csv> <대전_버스정류장.csv>
순서: refine_nopo.py → add_bus_stops.py → build_map.py

추가 컬럼:
  가까운정류장   가장 가까운 정류장명
  정류장거리(m)  직선거리
  도보(분)       직선거리 × 1.3(실제 길 보정) ÷ 80m/분
  주변정류장     반경 500m 안 정류장 최대 3곳 (이름이 같은 맞은편 정류장은 하나로)
정류장 데이터에는 경유 노선이 없다. 노선은 대전 BIS 정류소정보조회 API로 추후 보강.
"""
import csv, math, sys

RADIUS = 500
COLS = ["가까운정류장", "정류장거리(m)", "도보(분)", "주변정류장"]


def dist(a, b, c, d):
    r = 6371000
    p1, p2 = math.radians(a), math.radians(c)
    dp, dl = p2 - p1, math.radians(d - b)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def walk_min(m):
    return max(1, round(m * 1.3 / 80))


def main(nopo_path, stop_path):
    stops = [(s["정류장명"], float(s["와이좌표"]), float(s["엑스좌표"]))
             for s in csv.DictReader(open(stop_path, encoding="utf-8-sig"))
             if s["와이좌표"].strip()]
    rows = list(csv.DictReader(open(nopo_path, encoding="utf-8-sig")))
    cols = [c for c in rows[0] if c not in COLS] + COLS
    for x in rows:
        for c in COLS:
            x[c] = ""
        if not x["위도"].strip():
            continue
        lat, lng = float(x["위도"]), float(x["경도"])
        near = sorted((dist(lat, lng, s[1], s[2]), s[0]) for s in stops)
        d0, n0 = near[0]
        x["가까운정류장"], x["정류장거리(m)"], x["도보(분)"] = n0, round(d0), walk_min(d0)
        seen, around = set(), []
        for d, n in near:
            if d > RADIUS or len(around) == 3:
                break
            if n not in seen:
                seen.add(n)
                around.append(f"{n}({round(d)}m)")
        x["주변정류장"] = ", ".join(around)
    with open(nopo_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
