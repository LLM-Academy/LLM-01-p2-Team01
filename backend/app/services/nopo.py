"""노포 조회 (규칙 기반, AI 안 씀).

DB의 nopo 행을 docs/api.md 의 "노포 객체" 모양으로 바꾸고,
목록·한 곳·비슷한 노포를 찾는다.
"""

import os
import time
from datetime import date

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

# 걷는 시간이 DB에 미리 계산돼 있는 기준 장소 (api.md 의 near 값)
LANDMARKS = {
    "daejeon_station": {"name": "대전역", "column": "walk_min_daejeon_station"},
    "sungsimdang": {"name": "성심당", "column": "walk_min_sungsimdang"},
    "ballpark": {"name": "한화생명 볼파크", "column": "walk_min_ballpark"},
}
WALK_M_PER_MIN = 80  # 걷는 속도: 분당 80m (기획서·DB와 같은 값)

_SELECT = """
select n.*,
       coalesce(array_agg(t.name order by t.name) filter (where t.name is not null), '{}') as tag_names,
       (select coalesce(json_agg(json_build_object('name', m.name, 'price', m.price, 'is_main', m.is_main)
                                 order by m.sort_order), '[]'::json)
          from nopo_menu m where m.nopo_id = n.id) as menus,
       (select max(m.source) from nopo_menu m where m.nopo_id = n.id) as menus_source,
       (select max(m.checked_on) from nopo_menu m where m.nopo_id = n.id) as menus_checked_on,
       (select h.hours from nopo_hours h where h.nopo_id = n.id) as naver_hours,  -- 챗봇 날짜 추천에만 씀, 화면엔 안 보냄
       -- 이용자들이 도감에 올린 사진 중 종류별로 가장 최근 것. shortcut: card_photo 에 nopo_id 색인이 없다, 사진이 수천 장이 되면 더한다
       (select json_object_agg(p.kind, p.v) from (select kind, floor(extract(epoch from max(updated_at)))::bigint as v
          from card_photo where nopo_id = n.id group by kind) p) as photos
  from nopo n
  left join nopo_tag nt on nt.nopo_id = n.id
  left join tag t on t.id = nt.tag_id
"""


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10, row_factory=dict_row)


def tier(years, status):
    """도감 등급: 30~40년 일반, 40~50년 희귀, 50년+ 전설, 폐업 한정판 (기획서 4-3)."""
    if status == "closed":
        return "한정판"
    if years >= 50:
        return "전설"
    if years >= 40:
        return "희귀"
    return "일반"


def to_public(row):
    """DB 행 → api.md 의 노포 객체."""
    license_year = row["license_date"].year
    years = date.today().year - license_year
    if row["is_model_restaurant"]:
        hygiene = "모범음식점"
    elif row["is_food_safe"]:
        hygiene = "안심식당"
    else:
        hygiene = None
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "district": row["district"],
        "dong": row["dong"],
        "address": row["address"],
        "lat": row["lat"],
        "lng": row["lng"],
        "license_year": license_year,
        "years": years,
        "tier": tier(years, row["status"]),
        "photos": {kind: f"/api/nopo/{row['id']}/photos/{kind}?v={v}" for kind, v in (row["photos"] or {}).items()},
        "menu": row["menu_keyword"],
        "menus": row["menus"],
        "menus_source": row["menus_source"],
        "menus_checked_on": row["menus_checked_on"].isoformat() if row["menus_checked_on"] else None,
        "tags": list(row["tag_names"]),
        "is_baekyeon": row["is_baekyeon"],
        "good_price": {"menu": row["good_price_menu"]} if row["is_good_price"] else None,
        "hygiene": hygiene,
        "kakao_place_id": row["kakao_place_id"],
        "walk_min": {key: row[lm["column"]] for key, lm in LANDMARKS.items()},
        "open_hours": row["open_hours"],
        "closed_days": row["closed_days"],
        "parking": row["parking"],
    }


def list_nopo(district=None, dong=None, category=None, tags=(), near=None, max_walk=None):
    """GET /api/nopo. 모든 조건은 선택이고, 준 조건은 모두 만족해야 한다."""
    where = [sql.SQL("n.status = 'confirmed'")]
    params = []
    for column, value in (("district", district), ("dong", dong), ("category", category)):
        if value:
            where.append(sql.SQL("n.{} = %s").format(sql.Identifier(column)))
            params.append(value)
    for tag in tags:
        where.append(sql.SQL(
            "exists (select 1 from nopo_tag x join tag y on y.id = x.tag_id"
            " where x.nopo_id = n.id and y.name = %s)"
        ))
        params.append(tag)

    order = sql.SQL("n.license_date, n.id")
    if near:
        walk_col = sql.Identifier(LANDMARKS[near]["column"])  # near 는 정해진 3개 중 하나만 받는다
        if max_walk is not None:
            where.append(sql.SQL("n.{} <= %s").format(walk_col))
            params.append(max_walk)
        order = sql.SQL("n.{}, n.id").format(walk_col)

    query = sql.SQL("{} where {} group by n.id order by {}").format(
        sql.SQL(_SELECT), sql.SQL(" and ").join(where), order
    )
    with connect() as conn:
        return [to_public(r) for r in conn.execute(query, params).fetchall()]


MAX_PHOTOS = 30  # 상세 화면에 보여 줄 사진 수 (docs/api.md)


def list_photos(nopo_id):
    """GET /api/nopo/{id}/photos. 이용자들이 올린 사진 모두, 최근 것부터. n 은 그 종류(가게·메뉴)에서 몇 번째로 최근인지."""
    with connect() as conn:
        rows = conn.execute(
            """select kind, floor(extract(epoch from updated_at))::bigint as v,
                      (updated_at at time zone 'Asia/Seoul')::date as day,
                      row_number() over (partition by kind order by updated_at desc, user_id) - 1 as n
                 from card_photo where nopo_id = %s
                order by updated_at desc, user_id, kind desc limit %s""",
            [nopo_id, MAX_PHOTOS],
        ).fetchall()
    return [
        {"kind": r["kind"], "url": f"/api/nopo/{nopo_id}/photos/{r['kind']}/{r['n']}?v={r['v']}", "date": r["day"].isoformat()}
        for r in rows
    ]


def get_photo(nopo_id, kind, n=0):
    """이용자들이 올린 그 노포 사진 중 n번째로 최근 것 (image, mime). 0 이 가장 최근. 누가 올렸는지는 알리지 않는다."""
    with connect() as conn:
        row = conn.execute(
            "select image, mime from card_photo where nopo_id = %s and kind = %s order by updated_at desc, user_id limit 1 offset %s",
            [nopo_id, kind, n],
        ).fetchone()
    return (bytes(row["image"]), row["mime"]) if row else None


def get_nopo(nopo_id):
    """GET /api/nopo/{id}. 없으면 None. 비슷한 노포 3곳(태그가 많이 겹치는 순)을 함께 준다."""
    with connect() as conn:
        row = conn.execute(
            sql.SQL("{} where n.id = %s and n.status <> 'review' group by n.id").format(sql.SQL(_SELECT)),
            [nopo_id],
        ).fetchone()
        if row is None:
            return None
        similar_ids = [r["id"] for r in conn.execute(
            """
            select b.nopo_id as id, count(*) as shared
              from nopo_tag a
              join nopo_tag b on b.tag_id = a.tag_id and b.nopo_id <> a.nopo_id
              join nopo n2 on n2.id = b.nopo_id
             where a.nopo_id = %s and n2.status = 'confirmed'
             group by b.nopo_id, n2.category
             order by shared desc, (n2.category = %s) desc, b.nopo_id
             limit 3
            """,
            [nopo_id, row["category"]],
        ).fetchall()]
        similar_rows = conn.execute(
            sql.SQL("{} where n.id = any(%s) group by n.id").format(sql.SQL(_SELECT)), [similar_ids]
        ).fetchall()
    by_id = {r["id"]: r for r in similar_rows}
    result = to_public(row)
    result["similar"] = [to_public(by_id[i]) for i in similar_ids if i in by_id]
    return result


_cache = {"at": 0.0, "rows": []}
_CACHE_SECONDS = 300


def all_confirmed():
    """챗봇용: 영업 중인 노포 전부 (DB 행 그대로). 5분 동안 메모리에 담아 둔다."""
    if time.time() - _cache["at"] > _CACHE_SECONDS or not _cache["rows"]:
        with connect() as conn:
            _cache["rows"] = conn.execute(
                sql.SQL("{} where n.status = 'confirmed' group by n.id order by n.id").format(sql.SQL(_SELECT))
            ).fetchall()
        _cache["at"] = time.time()
    return _cache["rows"]
