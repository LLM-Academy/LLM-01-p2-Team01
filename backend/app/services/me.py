"""마이페이지: 내 정보·사진·취향 설정·찜·다녀온 곳·추천 기록 (규칙 기반, AI 안 씀).

DB 표: users(닉네임), user_avatar, user_pref, rec_history (006), favorite, card (001), review (007), saved_course (010).
"""

import os
from collections import Counter
from datetime import date

import psycopg
from psycopg.rows import dict_row

PRIORITIES = ("distance", "price", "likes")  # 조건이 다 안 맞을 때 먼저 볼 순서: 거리·가격·찜 수
HIDDEN_TAGS = {"영업확인필요", "전화확인필요"}  # 취향 계산·설정에 쓰지 않는 태그
MAX_AVATAR = 300_000
MAX_COURSES = 100  # 한 사람이 저장할 수 있는 코스 수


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
    """탈퇴: users 행을 지우면 사진·취향·기록·찜·도감이 CASCADE 로 같이 지워진다.
    후기는 남긴다: 누구였는지 알 수 없는 '탈퇴한 사용자' 계정을 새로 만들어 옮긴 뒤 지운다."""
    with connect() as conn:
        if conn.execute("select 1 from review where user_id = %s limit 1", [user_id]).fetchone():
            conn.execute(
                """with gone as (
                       insert into users (provider, provider_id, nickname)
                       select provider, 'deleted:' || gen_random_uuid(), '탈퇴한 사용자' from users where id = %s
                       returning id)
                   update review set user_id = (select id from gone) where user_id = %s""",
                [user_id, user_id],
            )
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
                       exists(select 1 from card c where c.nopo_id = n.id and c.user_id = %s) as visited,
                       exists(select 1 from review r where r.nopo_id = n.id and r.user_id = %s) as reviewed,
                       s.{time_col} as saved_at
                  from {table} s
                  join nopo n on n.id = s.nopo_id and n.status <> 'review'
                  left join nopo_tag nt on nt.nopo_id = n.id
                  left join tag t on t.id = nt.tag_id
                 where s.user_id = %s
                 group by n.id, s.{time_col}
                 order by s.{time_col} desc""",
            [user_id, user_id, user_id, user_id],
        ).fetchall()
    return [{**_public(r), "saved": r["saved"], "visited": r["visited"], "reviewed": r["reviewed"], "saved_at": r["saved_at"].isoformat()} for r in rows]


def toggle(user_id, table, nopo_id, on):
    with connect() as conn:
        if not conn.execute("select 1 from nopo where id = %s and status <> 'review'", [nopo_id]).fetchone():
            return None
        # 다녀옴을 풀면 후기를 고치거나 지울 화면이 없어진다
        if table == "card" and not on and conn.execute(
            "select 1 from review where user_id = %s and nopo_id = %s", [user_id, nopo_id]
        ).fetchone():
            return "has_review"
        if on:
            conn.execute(f"insert into {table} (user_id, nopo_id) values (%s, %s) on conflict do nothing", [user_id, nopo_id])
        else:
            conn.execute(f"delete from {table} where user_id = %s and nopo_id = %s", [user_id, nopo_id])
        likes = conn.execute("select count(*) as n from favorite where nopo_id = %s", [nopo_id]).fetchone()["n"]
    return {"nopo_id": nopo_id, "on": on, "likes": likes}


# ---------- 도감 카드 사진 (009_card_photo.sql) ----------
# 이 주소들은 올린 사람만 본다. 노포지도 목록에는 가장 최근 사진이, 상세 카드에는 올라온 사진 모두가 누구에게나 보인다(services/nopo.py). 카드를 지우거나 탈퇴하면 표의 CASCADE 로 같이 지워진다

MAX_PHOTO = 500_000


def save_card(user_id, nopo_id, photos):
    """photos: {"out": (image, mime), "menu": (image, mime)} 중 하나나 둘. 카드와 사진을 한 번에 넣는다(하나라도 실패하면 모두 취소). 있던 카드는 사진만 바꾼다."""
    with connect() as conn:
        if not conn.execute("select 1 from nopo where id = %s and status <> 'review'", [nopo_id]).fetchone():
            return None
        conn.execute("insert into card (user_id, nopo_id) values (%s, %s) on conflict do nothing", [user_id, nopo_id])
        for kind, (image, mime) in photos.items():
            conn.execute(
                """insert into card_photo (user_id, nopo_id, kind, image, mime) values (%s, %s, %s, %s, %s)
                   on conflict (user_id, nopo_id, kind) do update set image = excluded.image, mime = excluded.mime, updated_at = now()""",
                [user_id, nopo_id, kind, image, mime],
            )
    return card_photos(user_id)[nopo_id]


def card_photos(user_id):
    """내 카드 사진 주소 {노포 id: {"out": 주소, "menu": 주소}}. v 는 사진을 바꿨을 때 새로 받게 하려고 붙인다."""
    with connect() as conn:
        rows = conn.execute("select nopo_id, kind, updated_at from card_photo where user_id = %s", [user_id]).fetchall()
    found = {}
    for r in rows:
        found.setdefault(r["nopo_id"], {})[r["kind"]] = f"/api/cards/{r['nopo_id']}/photos/{r['kind']}?v={int(r['updated_at'].timestamp())}"
    return found


def card_photo(user_id, nopo_id, kind):
    with connect() as conn:
        row = conn.execute("select image, mime from card_photo where user_id = %s and nopo_id = %s and kind = %s", [user_id, nopo_id, kind]).fetchone()
    return (bytes(row["image"]), row["mime"]) if row else None


# ---------- 저장한 코스 ----------
# 인기 코스는 들를 곳 대신 "인기코스:ss-1"처럼 코스 이름표 하나만 담는다 (화면이 courses.json 에서 찾는다)
# 노포·들를 곳 이름·출발지만 담는다. 좌표와 걷는 길은 화면이 이름으로 다시 찾는다 (010_saved_course.sql)

def list_courses(user_id):
    with connect() as conn:
        rows = conn.execute(
            """select c.id, c.nopo_id, c.spots, c.start from saved_course c
                 join nopo n on n.id = c.nopo_id and n.status <> 'review'
                where c.user_id = %s order by c.created_at desc, c.id desc""",
            [user_id],
        ).fetchall()
    return [{"id": r["id"], "nopo_id": r["nopo_id"], "spots": list(r["spots"]), "start": r["start"]} for r in rows]


def save_course(user_id, nopo_id, spots, start):
    """같은 코스를 또 저장하면 이미 있는 것의 id 를 준다."""
    with connect() as conn:
        if not conn.execute("select 1 from nopo where id = %s and status <> 'review'", [nopo_id]).fetchone():
            return None
        if conn.execute("select count(*) as n from saved_course where user_id = %s", [user_id]).fetchone()["n"] >= MAX_COURSES:
            return "full"
        return conn.execute(
            """insert into saved_course (user_id, nopo_id, spots, start) values (%s, %s, %s, %s)
               on conflict (user_id, nopo_id, spots, start) do update set start = excluded.start
               returning id""",
            [user_id, nopo_id, spots, start],
        ).fetchone()["id"]


def delete_course(user_id, course_id):
    with connect() as conn:
        conn.execute("delete from saved_course where id = %s and user_id = %s", [course_id, user_id])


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

MAX_HISTORY = 30


def add_history(user_id, asked, nopo_ids):
    """asked: 추천받을 때의 조건 한 줄(손님이 쓴 문장이 아니다). 최근 30개만 두고 오래된 것은 지운다."""
    with connect() as conn:
        new_id = conn.execute(
            "insert into rec_history (user_id, asked, nopo_ids) values (%s, %s, %s) returning id",
            [user_id, asked, nopo_ids],
        ).fetchone()["id"]
        conn.execute(
            """delete from rec_history where user_id = %s and id not in (
                   select id from rec_history where user_id = %s order by id desc limit %s)""",
            [user_id, user_id, MAX_HISTORY],
        )
        return new_id


def list_history(user_id, limit=MAX_HISTORY):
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
    """찜·다녀온 곳은 2점, 별점 4점 이상 준 노포와 취향 설정 태그는 3점으로 태그를 센다.
    추천 기록은 세지 않는다: 추천받기만 해도 취향으로 굳어져 비슷한 집만 나오게 된다."""
    rows = conn.execute(
        """with src as (
               select nopo_id, 2 as w from favorite where user_id = %s
               union all select nopo_id, 2 from card where user_id = %s
               union all select nopo_id, 3 from review where user_id = %s and stars >= 4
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
                      (select count(*) from rec_history h where h.user_id = u.id) as history,
                      (select count(*) from saved_course s where s.user_id = u.id) as courses
                 from users u where u.id = %s""",
            [user_id],
        ).fetchone()
        if not u:
            return None
        pref = get_pref(conn, user_id)
        counts = {"favorites": u["favorites"], "visited": u["visited"], "history": u["history"], "courses": u["courses"]}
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


# ---------- 후기(별점) ----------

def reviews_of(nopo_id, user_id=None, limit=20):
    """노포 한 곳의 평균 별점·후기 수·최근 후기, 로그인했으면 내 후기."""
    with connect() as conn:
        stat = conn.execute(
            "select round(avg(stars), 1) as avg, count(*) as n from review where nopo_id = %s and not hidden", [nopo_id]
        ).fetchone()
        rows = conn.execute(
            """select r.stars, r.body, r.updated_at, u.nickname, r.user_id = %s as mine
                 from review r join users u on u.id = r.user_id
                where r.nopo_id = %s and not r.hidden and r.body <> ''
                order by r.updated_at desc limit %s""",
            [user_id or 0, nopo_id, limit],
        ).fetchall()
        mine = conn.execute(
            "select stars, body from review where user_id = %s and nopo_id = %s", [user_id, nopo_id]
        ).fetchone() if user_id else None
    return {
        "nopo_id": nopo_id,
        "avg": float(stat["avg"]) if stat["avg"] is not None else None,
        "count": stat["n"],
        "mine": dict(mine) if mine else None,
        "items": [{"nickname": r["nickname"] or "손님", "stars": r["stars"], "body": r["body"],
                   "date": r["updated_at"].date().isoformat(), "mine": r["mine"]} for r in rows],
    }


def set_review(user_id, nopo_id, stars, body):
    with connect() as conn:
        if not conn.execute("select 1 from nopo where id = %s and status <> 'review'", [nopo_id]).fetchone():
            return None
        # 별점은 다녀온 집(도감 card)에만: 안 가 본 사람이 점수를 매기지 못하게
        if not conn.execute("select 1 from card where user_id = %s and nopo_id = %s", [user_id, nopo_id]).fetchone():
            return "not_visited"
        conn.execute(
            """insert into review (user_id, nopo_id, stars, body) values (%s, %s, %s, %s)
               on conflict (user_id, nopo_id) do update set stars = excluded.stars, body = excluded.body,
                                                            updated_at = now()""",
            [user_id, nopo_id, stars, body],
        )
    return reviews_of(nopo_id, user_id)


def delete_review(user_id, nopo_id):
    with connect() as conn:
        conn.execute("delete from review where user_id = %s and nopo_id = %s", [user_id, nopo_id])
    return reviews_of(nopo_id, user_id)


# ---------- 챗봇 추천에 쓸 것 ----------

def popularity(conn):
    """노포별 찜 수·평균 별점·후기 수. 찜도 후기도 없는 노포는 빠진다."""
    out = {}
    for r in conn.execute("select nopo_id, count(*) as n from favorite group by nopo_id").fetchall():
        out[r["nopo_id"]] = {"likes": r["n"], "avg": None, "reviews": 0}
    for r in conn.execute(
        "select nopo_id, avg(stars)::float as avg, count(*) as n from review where not hidden group by nopo_id"
    ).fetchall():
        out.setdefault(r["nopo_id"], {"likes": 0}).update(avg=r["avg"], reviews=r["n"])
    return out


def scores():
    """노포지도 정렬(좋아요 많은 순·별점 높은 순)에 쓰는 값."""
    with connect() as conn:
        return popularity(conn)


def for_chat(user_id=None):
    """챗봇 추천 점수에 쓰는 값 (docs/api.md "추천 챗봇 · 내 취향 반영").
    pop: 노포별 찜 수·평균 별점(누구나). 로그인했으면 취향 태그 점수, 우선순위, 자주 가는 동네,
    다시 추천하지 않을 집(내가 별점 2점 이하 준 집)도 준다. DB 오류면 빈 값으로 추천만 계속한다."""
    out = {"pop": {}, "tags": {}, "priority": list(PRIORITIES), "areas": [], "disliked": set()}
    try:
        with connect() as conn:
            out["pop"] = popularity(conn)
            if user_id:
                pref = get_pref(conn, user_id)
                t = taste(conn, user_id, pref, {})
                out["tags"] = {x["tag"]: x["score"] for x in t["tags"]}
                out["priority"] = pref["priority"]
                out["areas"] = pref["areas"]
                out["disliked"] = {r["nopo_id"] for r in conn.execute(
                    "select nopo_id from review where user_id = %s and stars <= 2", [user_id]).fetchall()}
    except Exception:  # 취향을 못 읽어도 추천은 계속한다
        pass
    return out
