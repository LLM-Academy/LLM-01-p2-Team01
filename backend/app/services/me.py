"""마이페이지: 내 정보·사진·취향 설정·찜·다녀온 곳·추천 기록 (규칙 기반, AI 안 씀).

DB 표: users(닉네임), user_avatar, user_pref, rec_history (005), favorite, card (001).
"""

import os
from collections import Counter
from datetime import date

import psycopg
from psycopg.rows import dict_row

PRIORITIES = ("distance", "price", "likes")  # 조건이 다 안 맞을 때 먼저 볼 순서: 거리·가격·찜 수
HIDDEN_TAGS = {"영업확인필요", "전화확인필요"}  # 취향 계산·설정에 쓰지 않는 태그
MAX_AVATAR = 300_000


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10, row_factory=dict_row)


def is_area(tag):
    return tag.endswith("근처") or tag == "대전외곽"


# ---------- 계정 ----------

def get_or_create_user(provider, provider_id, nickname):
    with connect() as conn:
        row = conn.execute(
            "select id from users where provider = %s and provider_id = %s", [provider, provider_id]
        ).fetchone()
        if row:
            return row["id"]
        return conn.execute(
            "insert into users (provider, provider_id, nickname) values (%s, %s, %s) returning id",
            [provider, provider_id, nickname],
        ).fetchone()["id"]


def delete_user(user_id):
    """탈퇴: users 행을 지우면 사진·취향·기록·찜·도감이 CASCADE 로 같이 지워진다."""
    with connect() as conn:
        conn.execute("delete from users where id = %s", [user_id])


def set_nickname(user_id, nickname):
    with connect() as conn:
        conn.execute("update users set nickname = %s where id = %s", [nickname, user_id])


# ---------- 사진 ----------

def set_avatar(user_id, image, mime):
    with connect() as conn:
        conn.execute(
            """insert into user_avatar (user_id, image, mime) values (%s, %s, %s)
               on conflict (user_id) do update set image = excluded.image, mime = excluded.mime, updated_at = now()""",
            [user_id, image, mime],
        )


def get_avatar(user_id):
    with connect() as conn:
        row = conn.execute("select image, mime from user_avatar where user_id = %s", [user_id]).fetchone()
    return (bytes(row["image"]), row["mime"]) if row else None


def delete_avatar(user_id):
    with connect() as conn:
        conn.execute("delete from user_avatar where user_id = %s", [user_id])


# ---------- 취향 설정 ----------

def get_pref(conn, user_id):
    row = conn.execute("select tags, priority, areas from user_pref where user_id = %s", [user_id]).fetchone()
    if not row:
        return {"tags": [], "priority": list(PRIORITIES), "areas": []}
    priority = list(row["priority"]) + [p for p in PRIORITIES if p not in row["priority"]]
    return {"tags": list(row["tags"]), "priority": priority, "areas": list(row["areas"])}


def set_pref(user_id, tags, priority, areas):
    with connect() as conn:
        conn.execute(
            """insert into user_pref (user_id, tags, priority, areas) values (%s, %s, %s, %s)
               on conflict (user_id) do update set tags = excluded.tags, priority = excluded.priority,
                                                   areas = excluded.areas, updated_at = now()""",
            [user_id, tags, priority, areas],
        )
        return get_pref(conn, user_id)


def tag_options():
    """취향 설정에서 고를 태그(노포 수 많은 순)와 자주 가는 동네(랜드마크 태그)."""
    with connect() as conn:
        rows = conn.execute(
            """select t.name, count(*) as cnt from tag t join nopo_tag nt on nt.tag_id = t.id
                 join nopo n on n.id = nt.nopo_id and n.status = 'confirmed'
                group by t.name order by cnt desc, t.name"""
        ).fetchall()
    tags = [{"tag": r["name"], "count": r["cnt"]} for r in rows if r["name"] not in HIDDEN_TAGS]
    return {
        "tags": [t for t in tags if not is_area(t["tag"])],
        "areas": [t for t in tags if is_area(t["tag"])],
    }


# ---------- 노포 목록 (찜·다녀온 곳·기록에서 같이 씀) ----------

_NOPO = """
select n.id, n.name, n.category, n.district, n.dong, n.license_date,
       coalesce(array_agg(t.name order by t.name) filter (where t.name is not null), '{}') as tags,
       (select count(*) from favorite f where f.nopo_id = n.id) as likes
  from nopo n
  left join nopo_tag nt on nt.nopo_id = n.id
  left join tag t on t.id = nt.tag_id
 where n.id = any(%s) and n.status <> 'review'
 group by n.id
"""


def _public(r):
    year = r["license_date"].year
    return {
        "id": r["id"], "name": r["name"], "category": r["category"],
        "district": r["district"], "dong": r["dong"],
        "license_year": year, "years": date.today().year - year,
        "tags": [t for t in r["tags"] if t not in HIDDEN_TAGS],
        "likes": r["likes"],
    }


def _nopo_by_id(conn, ids):
    if not ids:
        return {}
    return {r["id"]: _public(r) for r in conn.execute(_NOPO, [list(ids)]).fetchall()}


def _ids(conn, table, user_id, time_col):
    return [r["nopo_id"] for r in conn.execute(
        f"select nopo_id from {table} where user_id = %s order by {time_col} desc", [user_id]
    ).fetchall()]


def list_saved(user_id, table):
    """table: favorite(찜) 또는 card(다녀온 곳·도감). 쿼리 한 번으로 노포 정보와 내 찜·다녀옴 표시까지."""
    time_col = "created_at" if table == "favorite" else "acquired_at"
    with connect() as conn:
        rows = conn.execute(
            f"""select n.id, n.name, n.category, n.district, n.dong, n.license_date,
                       coalesce(array_agg(t.name order by t.name) filter (where t.name is not null), '{{}}') as tags,
                       (select count(*) from favorite f where f.nopo_id = n.id) as likes,
                       exists(select 1 from favorite f where f.nopo_id = n.id and f.user_id = %s) as saved,
                       exists(select 1 from card c where c.nopo_id = n.id and c.user_id = %s) as visited
                  from {table} s
                  join nopo n on n.id = s.nopo_id and n.status <> 'review'
                  left join nopo_tag nt on nt.nopo_id = n.id
                  left join tag t on t.id = nt.tag_id
                 where s.user_id = %s
                 group by n.id, s.{time_col}
                 order by s.{time_col} desc""",
            [user_id, user_id, user_id],
        ).fetchall()
    return [{**_public(r), "saved": r["saved"], "visited": r["visited"]} for r in rows]


def toggle(user_id, table, nopo_id, on):
    with connect() as conn:
        if not conn.execute("select 1 from nopo where id = %s and status <> 'review'", [nopo_id]).fetchone():
            return None
        if on:
            conn.execute(f"insert into {table} (user_id, nopo_id) values (%s, %s) on conflict do nothing", [user_id, nopo_id])
        else:
            conn.execute(f"delete from {table} where user_id = %s and nopo_id = %s", [user_id, nopo_id])
        likes = conn.execute("select count(*) as n from favorite where nopo_id = %s", [nopo_id]).fetchone()["n"]
    return {"nopo_id": nopo_id, "on": on, "likes": likes}


def likes(nopo_ids, user_id=None):
    """하트 옆 숫자: 노포별 찜 수, 로그인했으면 내가 찜했는지도."""
    if not nopo_ids:
        return {}
    with connect() as conn:
        rows = conn.execute(
            "select nopo_id, count(*) as n from favorite where nopo_id = any(%s) group by nopo_id", [list(nopo_ids)]
        ).fetchall()
        mine = set(_ids(conn, "favorite", user_id, "created_at")) if user_id else set()
    counts = {r["nopo_id"]: r["n"] for r in rows}
    return {str(i): {"likes": counts.get(i, 0), "saved": i in mine} for i in nopo_ids}


# ---------- 추천 기록 ----------

def add_history(user_id, asked, nopo_ids):
    with connect() as conn:
        return conn.execute(
            "insert into rec_history (user_id, asked, nopo_ids) values (%s, %s, %s) returning id",
            [user_id, asked, nopo_ids],
        ).fetchone()["id"]


def list_history(user_id, limit=30):
    with connect() as conn:
        rows = conn.execute(
            "select id, asked, nopo_ids, created_at from rec_history where user_id = %s order by created_at desc limit %s",
            [user_id, limit],
        ).fetchall()
        by_id = _nopo_by_id(conn, {i for r in rows for i in r["nopo_ids"]})
    return [{
        "id": r["id"], "asked": r["asked"], "created_at": r["created_at"].isoformat(),
        "nopo": [by_id[i] for i in r["nopo_ids"] if i in by_id],
    } for r in rows]


def delete_history(user_id, history_id=None):
    with connect() as conn:
        if history_id is None:
            conn.execute("delete from rec_history where user_id = %s", [user_id])
        else:
            conn.execute("delete from rec_history where user_id = %s and id = %s", [user_id, history_id])


# ---------- 노포 취향 ----------

def taste(conn, user_id, pref, counts):
    """찜·다녀온 곳은 2점, 추천받은 노포는 1점, 취향 설정 태그는 3점으로 태그를 센다 (쿼리 한 번)."""
    rows = conn.execute(
        """with src as (
               select nopo_id, 2 as w from favorite where user_id = %s
               union all select nopo_id, 2 from card where user_id = %s
               union all select unnest(nopo_ids), 1 from rec_history where user_id = %s
           )
           select t.name, sum(src.w) as score
             from src
             join nopo n on n.id = src.nopo_id and n.status <> 'review'
             join nopo_tag nt on nt.nopo_id = n.id
             join tag t on t.id = nt.tag_id
            group by t.name""",
        [user_id, user_id, user_id],
    ).fetchall()
    score = Counter({r["name"]: int(r["score"]) for r in rows})
    for t in pref["tags"]:
        score[t] += 3
    ranked = [{"tag": t, "score": s} for t, s in score.most_common() if t not in HIDDEN_TAGS]
    food = [r for r in ranked if not is_area(r["tag"])]
    areas = [r for r in ranked if is_area(r["tag"])]
    if food:
        label = " · ".join(f"#{r['tag']}" for r in food[:2]) + " 파"
    else:
        label = "아직 취향을 모르겠어유. 노포를 찜하거나 취향을 골라 주세요"
    return {"label": label, "tags": food[:12], "areas": areas[:5], "based_on": {**counts, "pref_tags": len(pref["tags"])}}


def get_me(user_id):
    with connect() as conn:
        u = conn.execute(
            """select u.id, u.provider, u.nickname, u.created_at,
                      (select updated_at from user_avatar a where a.user_id = u.id) as avatar_at,
                      (select count(*) from favorite f where f.user_id = u.id) as favorites,
                      (select count(*) from card c where c.user_id = u.id) as visited,
                      (select count(*) from rec_history h where h.user_id = u.id) as history
                 from users u where u.id = %s""",
            [user_id],
        ).fetchone()
        if not u:
            return None
        pref = get_pref(conn, user_id)
        counts = {"favorites": u["favorites"], "visited": u["visited"], "history": u["history"]}
        return {
            "id": u["id"],
            "nickname": u["nickname"],
            "provider": u["provider"],
            "joined": u["created_at"].date().isoformat(),
            "days": (date.today() - u["created_at"].date()).days + 1,
            # 사진이 바뀌면 주소가 바뀌어서 브라우저가 새 사진을 받는다
            "avatar_url": f"/api/me/avatar?v={int(u['avatar_at'].timestamp())}" if u["avatar_at"] else None,
            "counts": counts,
            "pref": pref,
            "taste": taste(conn, user_id, pref, counts),
        }
