"""지하철역·대학교 '○○근처' 태그를 DB 에 더한다 (walks.json 의 실제 걷는 거리 사용).

규칙은 기존 랜드마크 태그와 같다: 걸어서 10분 안, 한 집에 하나(가장 가까운 곳), 근처 노포가 3곳 미만이면 붙이지 않는다.
이미 '○○근처' 가 있는 노포는 건드리지 않는다. 지우는 것은 없고, 다시 돌리면 더할 것이 없다.
data/대전_노포_태그.csv 에는 '○○근처' 태그가 없다. load_nopo.py 로 DB 를 다시 채우면 이 태그가 지워지니 다시 돌린다.
실행: python pipeline/add_near_tags.py [--db]   (--db 가 없으면 몇 곳에 붙는지만 보여 준다. --db 는 배포 앱에 바로 보인다)
"""
import json
import re
import sys
from collections import defaultdict

from load_nopo import connect, database_url
from make_walks import M_PER_MIN, MOCKS

LIMIT_MIN, MIN_NOPO = 10, 3
# 지하철역·대학교가 아니거나 DB 에 이미 태그가 있는 기준 장소
SKIP = {"성심당", "볼파크", "중앙시장", "도마시장", "대전시청", "대전복합터미널", "서대전역",
        "대전역", "유성온천역", "용문역", "신탄진역", "충남대"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    js = (MOCKS.parent / "lib" / "shared.js").read_text(encoding="utf-8")
    names = re.findall(r"name: '([^']+)'", js[js.index("export const LMS"):js.index("export const LMK")])
    lm = json.loads((MOCKS / "walks.json").read_text(encoding="utf-8"))["lm"]
    assert all(len(v) == len(names) for v in lm.values()), "LMS 가 바뀌었으니 make_walks.py 를 먼저 돌린다"

    conn = connect(database_url())
    cur = conn.cursor()
    cur.execute("select id from nopo n where status = 'confirmed' and not exists (select 1 from nopo_tag nt "
                "join tag t on t.id = nt.tag_id where nt.nopo_id = n.id and right(t.name, 2) = '근처') order by id")
    near = defaultdict(list)
    for (nid,) in cur.fetchall():
        walks = [(m, n) for m, n in zip(lm.get(str(nid), []), names) if m is not None and n not in SKIP]
        if walks and round(min(walks)[0] / M_PER_MIN) <= LIMIT_MIN:
            near[min(walks)[1] + "근처"].append(nid)
    near = {t: v for t, v in near.items() if len(v) >= MIN_NOPO}
    for tag, v in sorted(near.items(), key=lambda x: -len(x[1])):
        print(tag, len(v))
    print("모두", sum(map(len, near.values())))

    if "--db" in sys.argv:
        for tag, v in near.items():
            cur.execute("insert into tag (name) select %s where not exists (select 1 from tag where name = %s)", (tag, tag))
            cur.executemany("insert into nopo_tag (nopo_id, tag_id) select %s, id from tag where name = %s", [(n, tag) for n in v])
        conn.commit()
        print("DB 에 더함")
    conn.close()


if __name__ == "__main__":
    main()
