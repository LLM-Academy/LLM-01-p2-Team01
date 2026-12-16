"""노포에서 명소·기준 장소까지 실제 걷는 길을 미리 계산한다 (직선거리 어림 대신).

입력
  길 데이터   OpenStreetMap 대전 길 (Overpass 로 받은 JSON). 파일이 없으면 받아서 그 자리에 저장한다
  노포       DB 의 확정 노포 좌표 (읽기만 한다)
  명소       frontend/src/mocks/spots.json, 인기 코스 courses.json, 기준 장소 LMS (frontend/src/lib/shared.js)
출력
  frontend/src/mocks/walks.json          노포↔명소, 명소↔명소 걷는 거리와 길, 노포↔기준 장소 거리
  frontend/src/mocks/course_walks.json   인기 코스 구간
  pipeline/data/대전_노포_태그.csv         성심당·대전역·야구장 도보(분) 칸
  --db 를 주면 DB 의 walk_min_* 세 칸도 바꾼다 (배포 앱에 바로 보인다)

노포·명소·인기 코스가 바뀌면 다시 돌린다. 걷는 시간은 화면에서 거리 ÷ 80m/분 (기획서 값).
길 데이터 © OpenStreetMap contributors, ODbL.
실행: python pipeline/make_walks.py <길데이터.json> [--db]
"""
import csv
import heapq
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

from load_nopo import TAG_CSV, connect, database_url

MOCKS = Path(__file__).resolve().parent.parent / "frontend" / "src" / "mocks"
BBOX = "36.1882,127.2749,36.4776,127.4990"  # 노포가 있는 범위 + 1.3km
M_PER_MIN = 80
NEAR_M = 15 * M_PER_MIN   # 코스는 걸어서 15분 안의 명소만
NEAR_N = 8                # 노포마다 가까운 명소 8곳까지 ("다른 코스" 네 번)
START_M = 30.5 * M_PER_MIN  # 출발지는 걸어서 30분까지 (반올림해서 30분)
LM_KEYS = {"sungsimdang": ("성심당도보(분)", "walk_min_sungsimdang"),
           "daejeon_station": ("대전역도보(분)", "walk_min_daejeon_station"),
           "ballpark": ("야구장도보(분)", "walk_min_ballpark")}
KY = 111195.0
KX = KY * math.cos(math.radians(36.35))


def read_osm(path):
    if not path.exists():
        q = f"[out:json][timeout:170];way[highway]({BBOX});out body qt;>;out skel qt;"
        req = urllib.request.Request("https://overpass-api.de/api/interpreter",
                                     data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "daejeon-course-walk/1.0"})
        path.write_bytes(urllib.request.urlopen(req, timeout=200).read())
    return json.loads(path.read_text(encoding="utf-8"))["elements"]


def walkable(t):
    h, foot = t["highway"], t.get("foot")
    if foot in ("yes", "designated", "permissive"):
        return h not in ("construction", "proposed")
    if foot in ("no", "private") or t.get("access") in ("no", "private"):
        return False
    if h in ("trunk", "trunk_link"):
        return any(t.get(k) in ("yes", "both", "left", "right") for k in ("sidewalk", "sidewalk:both"))
    return h not in ("motorway", "motorway_link", "construction", "proposed", "raceway", "bus_guideway", "abandoned", "corridor")


class Graph:
    def __init__(self, elements):
        self.pos = {e["id"]: (e["lon"] * KX, e["lat"] * KY) for e in elements if e["type"] == "node"}
        self.adj = defaultdict(dict)
        for e in elements:
            if e["type"] == "way" and walkable(e["tags"]):
                for a, b in zip(e["nodes"], e["nodes"][1:]):
                    if a in self.pos and b in self.pos and a != b:
                        self.link(a, b)
        self._keep_main()
        self.grid = defaultdict(list)
        for a in self.adj:
            for b in self.adj[a]:
                if a < b:
                    (x1, y1), (x2, y2) = self.pos[a], self.pos[b]
                    for i in range(int(min(x1, x2) // 100), int(max(x1, x2) // 100) + 1):
                        for j in range(int(min(y1, y2) // 100), int(max(y1, y2) // 100) + 1):
                            self.grid[i, j].append((a, b))
        self.on = defaultdict(list)  # 한 선분에 붙은 지점들

    def link(self, a, b):
        self.adj[a][b] = self.adj[b][a] = math.dist(self.pos[a], self.pos[b])

    def _keep_main(self):
        """동떨어진 길 조각(단지 안 등)에 붙으면 길을 못 찾으므로 가장 큰 덩어리만 쓴다."""
        seen, best = set(), []
        for s in self.adj:
            if s in seen:
                continue
            seen.add(s)
            part, stack = [], [s]
            while stack:
                u = stack.pop()
                part.append(u)
                for v in self.adj[u]:
                    if v not in seen:
                        seen.add(v)
                        stack.append(v)
            if len(part) > len(best):
                best = part
        self.adj = defaultdict(dict, {u: self.adj[u] for u in best})

    def attach(self, name, lat, lng):
        """지점을 가장 가까운 길 위의 점에 붙인다. 길까지의 거리(m)를 돌려준다."""
        x, y = lng * KX, lat * KY
        ci, cj = int(x // 100), int(y // 100)
        best = (1e9,)
        for r in range(1, 12):
            for i in range(ci - r, ci + r + 1):
                for j in range(cj - r, cj + r + 1):
                    for a, b in self.grid.get((i, j), ()):
                        (x1, y1), (x2, y2) = self.pos[a], self.pos[b]
                        dx, dy = x2 - x1, y2 - y1
                        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / ((dx * dx + dy * dy) or 1)))
                        p = (x1 + t * dx, y1 + t * dy)
                        d = math.dist(p, (x, y))
                        if d < best[0]:
                            best = (d, p, a, b)
            if best[0] <= r * 100:
                break
        d, p, a, b = best
        self.pos[name] = p
        for n in (a, b, *self.on[a, b]):
            self.link(name, n)
        self.on[a, b].append(name)
        return d

    def search(self, src, limit=1e9):
        dist, prev, heap, done = {src: 0}, {}, [(0, 0, src)], set()
        n = 0
        while heap:
            d, _, u = heapq.heappop(heap)
            if u in done:
                continue
            done.add(u)
            for v, w in self.adj[u].items():
                nd = d + w
                if nd <= limit and nd < dist.get(v, 1e18):
                    dist[v], prev[v] = nd, u
                    n += 1
                    heapq.heappush(heap, (nd, n, v))
        return dist, prev

    def path(self, prev, dst):
        """출발점 → dst 길을 [위도, 경도, 이후는 앞 점과의 차이...] 정수(10만분의 1도)로. 3m 안의 굴곡은 편다."""
        pts = [self.pos[dst]]
        while dst in prev:
            dst = prev[dst]
            pts.append(self.pos[dst])
        q = [(round(y / KY * 1e5), round(x / KX * 1e5)) for x, y in simplify(pts[::-1], 3)]
        out = list(q[0])
        for a, b in zip(q, q[1:]):
            out += [b[0] - a[0], b[1] - a[1]]
        return out


def simplify(pts, tol):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy

    def off(p):
        t = max(0, min(1, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L2)) if L2 else 0
        return math.dist(p, (x1 + t * dx, y1 + t * dy))
    i = max(range(1, len(pts) - 1), key=lambda k: off(pts[k]))
    if off(pts[i]) <= tol:
        return [pts[0], pts[-1]]
    return simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol)


def dump(path, note, body):
    """한 줄에 항목 하나씩 (git 에서 바뀐 곳이 보이게)."""
    one = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    parts = [f' "_설명": {one(note)}']
    for k, v in body.items():
        parts.append(f' "{k}": {{\n' + ",\n".join(f'  "{a}": {one(b)}' for a, b in v.items()) + "\n }")
    path.write_text("{\n" + ",\n".join(parts) + "\n}\n", encoding="utf-8", newline="\n")


def main():
    sys.setrecursionlimit(10000)
    sys.stdout.reconfigure(encoding="utf-8")
    g = Graph(read_osm(Path(sys.argv[1])))
    print("길 교차점", len(g.adj))
    conn = connect(database_url())
    cur = conn.cursor()
    cur.execute("select id, source_id, name, lat, lng from nopo where status = 'confirmed' and lat is not null order by id")
    nopo = [tuple(r) for r in cur.fetchall()]
    spots = json.loads((MOCKS / "spots.json").read_text(encoding="utf-8"))
    courses = json.loads((MOCKS / "courses.json").read_text(encoding="utf-8"))["courses"]
    js = (MOCKS.parent / "lib" / "shared.js").read_text(encoding="utf-8")
    js = js[js.index("export const LMS"):js.index("export const LMK")]
    lms = [(k, n, float(a), float(o)) for k, n, a, o in
           re.findall(r"\{ (?:key: '(\w+)', )?name: '([^']+)', lat: ([\d.]+), lng: ([\d.]+) \}", js)]
    assert lms and set(LM_KEYS) <= {l[0] for l in lms}, "shared.js 의 LMS 를 못 읽음"

    far = []
    for kind, items in (("n", [(r[0], r[2], r[3], r[4]) for r in nopo]),
                        ("s", [(i, s["n"], s["lat"], s["lng"]) for i, s in enumerate(spots)]),
                        ("l", [(i, *l[1:]) for i, l in enumerate(lms)])):
        for i, name, lat, lng in items:
            d = g.attach((kind, i), lat, lng)
            if d > 60:
                far.append(f"{name} {d:.0f}m")
    print("길에서 60m 넘게 떨어진 곳:", ", ".join(far))

    near, between = defaultdict(list), {}
    for i in range(len(spots)):
        dist, prev = g.search(("s", i), 2 * NEAR_M)
        for r in nopo:
            m = dist.get(("n", r[0]), 1e9)
            if m <= NEAR_M:
                near[r[0]].append((round(m), i, prev))
        for j in range(i + 1, len(spots)):
            if ("s", j) in dist:
                between[f"{i}-{j}"] = [round(dist["s", j]), g.path(prev, ("s", j))]
    near_out, pairs = {}, set()
    for r in nopo:
        rows = sorted(near.get(r[0], []), key=lambda x: x[:2])
        main_rows = [x for x in rows if "m" not in spots[x[1]]]
        # 동네 공원처럼 작은 곳(m)은 들를 곳이 2곳이 안 될 때만 채운다
        rows = sorted(main_rows + [x for x in rows if "m" in spots[x[1]]][:max(0, 2 - len(main_rows))], key=lambda x: x[:2])[:NEAR_N]
        # 명소 → 노포로 찾은 길이라 [명소 번호, 거리, 명소에서 노포까지 길]
        near_out[r[0]] = [[i, m, g.path(prev, ("n", r[0]))] for m, i, prev in rows]
        ids = [i for _, i, _ in rows]
        pairs |= {f"{min(a, b)}-{max(a, b)}" for a in ids for b in ids if a != b}
    between = {k: v for k, v in between.items() if k in pairs}

    lm_out, start, minutes = defaultdict(list), defaultdict(dict), defaultdict(dict)
    for i, (key, *_) in enumerate(lms):
        dist, prev = g.search(("l", i))
        for r in nopo:
            m = dist.get(("n", r[0]))
            lm_out[r[0]].append(None if m is None else round(m))
            if key and m is not None:
                minutes[r[1]][key] = round(m / M_PER_MIN)
                if m <= START_M:
                    start[r[0]][key] = g.path(prev, ("n", r[0]))

    note = ("pipeline/make_walks.py 결과 (손으로 고치지 않는다). 거리는 m, 길은 10만분의 1도 정수 [위도, 경도, 이후 차이…]. "
            "lm: 노포 id → LMS 순서대로 걷는 거리. near: 노포 id → [spots.json 번호, 거리, 명소→노포 길]. "
            "between: 명소 번호 쌍 → [거리, 길]. start: 노포 id → 기준 장소→노포 길. © OpenStreetMap contributors (ODbL)")
    dump(MOCKS / "walks.json", note, {"lm": lm_out, "near": near_out, "between": between, "start": start})

    by_id = {r[0]: r for r in nopo}
    cw = {}
    for c in courses:
        legs = []
        for k, s in enumerate(c["stops"]):
            lat, lng = by_id[s["id"]][3:5] if s["type"] == "nopo" else (s["lat"], s["lng"])
            g.attach(("c", c["id"], k), lat, lng)
            if k:
                dist, prev = g.search(("c", c["id"], k - 1), 5000)
                legs.append([round(dist["c", c["id"], k]), g.path(prev, ("c", c["id"], k))])
        cw[c["id"]] = legs
        print(c["id"], [l[0] for l in legs])
    dump(MOCKS / "course_walks.json",
         "pipeline/make_walks.py 결과. 인기 코스 id → 구간마다 [거리 m, 길]. © OpenStreetMap contributors (ODbL)", {"courses": cw})

    with open(TAG_CSV, encoding="utf-8-sig", newline="") as f:
        raw = csv.DictReader(f)
        fields, rows = raw.fieldnames, list(raw)
    for row in rows:
        for key, (col, _) in LM_KEYS.items():
            if key in minutes.get(row["노포ID"], {}):
                row[col] = minutes[row["노포ID"]][key]
    with open(TAG_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)

    cnt = [len(v) for v in near_out.values()]
    print(f"노포 {len(nopo)}곳, 명소 {len(spots)}곳: 코스 2곳 이상 {sum(c >= 2 for c in cnt)}, 1곳 {cnt.count(1)}, 없음 {cnt.count(0)}")
    if "--db" in sys.argv:
        sets = ", ".join(f"{c} = %s" for _, c in LM_KEYS.values())
        cur.executemany(f"update nopo set {sets} where source_id = %s",
                        [(*(m.get(k) for k in LM_KEYS), sid) for sid, m in minutes.items()])
        conn.commit()
        print("DB walk_min_* 갱신", len(minutes))
    conn.close()


if __name__ == "__main__":
    main()
