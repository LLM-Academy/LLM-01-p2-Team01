"""정제된 노포 CSV를 DB(nopo, tag, nopo_tag)에 넣는다.

입력: pipeline/data/대전_노포_정제.csv, 대전_노포_태그.csv, 대전_노포_카카오ID.csv, 대전_노포_보강.csv
DB:   DATABASE_URL 환경변수, 없으면 저장소 루트 .env 의 DATABASE_URL
      (Neon dev 에서 먼저 확인 → 같은 스크립트로 production)

실행 (저장소 루트에서):
  python pipeline/load_nopo.py --dry-run   # DB에 안 넣고 넣을 내용만 확인
  python pipeline/load_nopo.py             # 적재

다시 실행해도 안전하다:
- 노포는 source_id(인허가 관리번호)로 찾아 갱신한다. id 가 그대로라 찜·도감이 유지된다.
- 태그 연결은 적재하는 노포만 지우고 다시 만든다.
- CSV에 없는 노포는 지우지 않고 개수만 알려 준다.
- 전부 한 트랜잭션이라 중간에 실패하면 아무것도 바뀌지 않는다.
"""
import csv
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
NOPO_CSV = HERE / "data" / "대전_노포_정제.csv"
TAG_CSV = HERE / "data" / "대전_노포_태그.csv"
KAKAO_CSV = HERE / "data" / "대전_노포_카카오ID.csv"  # match_kakao.py 결과 (일치만 ID 있음)
ENRICH_CSV = HERE / "data" / "대전_노포_보강.csv"  # make_enrich.py 결과 (공공데이터 보강, 004)
CATEGORIES = {"밥·국", "고기", "면", "중식", "해산물", "주점", "분식", "제과"}  # 001_init.sql
DISTRICTS = {"동구", "중구", "서구", "유성구", "대덕구"}


def read_rows():
    nopo = list(csv.DictReader(open(NOPO_CSV, encoding="utf-8-sig")))
    detail = {r["노포ID"]: r for r in csv.DictReader(open(TAG_CSV, encoding="utf-8-sig"))}
    kakao = {}
    if KAKAO_CSV.exists():
        kakao = {r["노포ID"]: r["kakao_place_id"] for r in csv.DictReader(open(KAKAO_CSV, encoding="utf-8-sig"))}
    enrich = {r["노포ID"]: r for r in csv.DictReader(open(ENRICH_CSV, encoding="utf-8-sig"))}

    def minutes(v):
        return int(v) if v.strip() else None

    rows, problems = [], []
    for r in nopo:
        sid = r["노포ID"]
        d = detail.get(sid, {})
        e = enrich.get(sid, {})
        v = lambda k: (e.get(k) or "").strip() or None
        row = (
            sid,
            r["업소명"].strip(),
            r["음식분류"],
            r["구"],
            r["주소"].strip(),
            float(r["위도"]) if r["위도"] else None,
            float(r["경도"]) if r["경도"] else None,
            r["인허가일자"],
            int(r["신뢰도"]),
            r["등급"].startswith("A "),  # 'A 백년가게 인증'
            d.get("동") or None,
            d.get("메뉴키워드") or None,
            minutes(d.get("성심당도보(분)", "")),
            minutes(d.get("대전역도보(분)", "")),
            minutes(d.get("야구장도보(분)", "")),
            kakao.get(sid) or None,
            v("메뉴정보"), v("메뉴정보_출처"), v("업종_상가정보"),
            e.get("모범음식점") == "Y", v("모범음식점_주된음식"),
            e.get("착한가격업소") == "Y", v("착한가격메뉴"),
            e.get("식품안심업소") == "Y",
            v("tour_contentid"), v("주차"), v("영업시간_관광공사"), v("쉬는날_관광공사"),
            v("대표메뉴_관광공사"), v("취급메뉴_관광공사"),
        )
        if r["음식분류"] not in CATEGORIES:
            problems.append(f"{sid} {r['업소명']}: 분류 '{r['음식분류']}' 가 스키마 8개에 없음")
        if r["구"] not in DISTRICTS:
            problems.append(f"{sid} {r['업소명']}: 구 '{r['구']}'")
        if row[5] is None or row[6] is None:
            problems.append(f"{sid} {r['업소명']}: 좌표 없음")
        if not d:
            problems.append(f"{sid} {r['업소명']}: 태그 파일에 없음")
        if not e:
            problems.append(f"{sid} {r['업소명']}: 보강 파일에 없음")
        rows.append(row)

    ids = [r[0] for r in rows]
    if len(ids) != len(set(ids)):
        problems.append("노포ID 중복")

    # 태그는 '#' 를 떼고 저장한다 (화면에서 붙인다)
    nopo_tags = {sid: sorted({t.lstrip("#") for t in detail.get(sid, {}).get("태그", "").split() if t.lstrip("#")})
                 for sid in ids}
    return rows, nopo_tags, problems


def database_url():
    url = os.environ.get("DATABASE_URL")
    env = HERE.parent / ".env"
    if not url and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("DATABASE_URL="):
                url = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not url:
        sys.exit("DATABASE_URL 이 없습니다. 저장소 루트 .env 에 Neon dev 주소(direct)를 넣어 주세요.")
    return url


def connect(url):
    """팀 표준은 psycopg. 설치가 막힌 컴퓨터에서는 순수 Python 드라이버 pg8000 으로 접속한다."""
    try:
        import psycopg
        return psycopg.connect(url, connect_timeout=30)
    except ImportError:
        import ssl
        import pg8000.dbapi
        u = urlparse(url)
        return pg8000.dbapi.connect(
            user=unquote(u.username), password=unquote(u.password or ""),
            host=u.hostname, port=u.port or 5432, database=u.path.lstrip("/"),
            ssl_context=ssl.create_default_context(), timeout=30,
        )


def load(conn, rows, nopo_tags):
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO nopo (source_id, name, category, district, address, lat, lng,
                          license_date, trust_score, is_baekyeon,
                          dong, menu_keyword, walk_min_sungsimdang,
                          walk_min_daejeon_station, walk_min_ballpark, kakao_place_id,
                          menu_info, menu_source, biz_type, is_model_restaurant, model_main_food,
                          is_good_price, good_price_menu, is_food_safe,
                          tour_content_id, parking, open_hours, closed_days, tour_main_menu, tour_menus,
                          status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'confirmed')
        ON CONFLICT (source_id) DO UPDATE SET
            name = EXCLUDED.name, category = EXCLUDED.category,
            district = EXCLUDED.district, address = EXCLUDED.address,
            lat = EXCLUDED.lat, lng = EXCLUDED.lng,
            license_date = EXCLUDED.license_date, trust_score = EXCLUDED.trust_score,
            is_baekyeon = EXCLUDED.is_baekyeon, dong = EXCLUDED.dong,
            menu_keyword = EXCLUDED.menu_keyword,
            walk_min_sungsimdang = EXCLUDED.walk_min_sungsimdang,
            walk_min_daejeon_station = EXCLUDED.walk_min_daejeon_station,
            walk_min_ballpark = EXCLUDED.walk_min_ballpark,
            kakao_place_id = EXCLUDED.kakao_place_id,
            menu_info = EXCLUDED.menu_info, menu_source = EXCLUDED.menu_source,
            biz_type = EXCLUDED.biz_type,
            is_model_restaurant = EXCLUDED.is_model_restaurant, model_main_food = EXCLUDED.model_main_food,
            is_good_price = EXCLUDED.is_good_price, good_price_menu = EXCLUDED.good_price_menu,
            is_food_safe = EXCLUDED.is_food_safe,
            tour_content_id = EXCLUDED.tour_content_id, parking = EXCLUDED.parking,
            open_hours = EXCLUDED.open_hours, closed_days = EXCLUDED.closed_days,
            tour_main_menu = EXCLUDED.tour_main_menu, tour_menus = EXCLUDED.tour_menus,
            status = EXCLUDED.status
        """,
        rows,
    )

    all_tags = sorted({t for ts in nopo_tags.values() for t in ts})
    cur.executemany("INSERT INTO tag (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
                    [(t,) for t in all_tags])

    cur.execute("SELECT source_id, id FROM nopo WHERE source_id IS NOT NULL")
    nopo_id = dict(cur.fetchall())
    cur.execute("SELECT name, id FROM tag")
    tag_id = dict(cur.fetchall())

    loaded = [nopo_id[sid] for sid in nopo_tags]
    cur.execute("DELETE FROM nopo_tag WHERE nopo_id = ANY(%s)", (loaded,))
    pairs = [(nopo_id[sid], tag_id[t]) for sid, ts in nopo_tags.items() for t in ts]
    # 한국↔싱가포르(Neon) 왕복을 줄이려고 500개씩 한 문장으로 넣는다 (값은 모두 %s 바인딩)
    for i in range(0, len(pairs), 500):
        chunk = pairs[i:i + 500]
        cur.execute("INSERT INTO nopo_tag (nopo_id, tag_id) VALUES "
                    + ", ".join(["(%s, %s)"] * len(chunk)), [x for p in chunk for x in p])
    # 이제 어느 노포에도 안 붙는 태그(규칙에서 뺀 태그)는 지운다
    cur.execute("DELETE FROM tag WHERE name <> ALL(%s) AND NOT EXISTS (SELECT 1 FROM nopo_tag nt WHERE nt.tag_id = tag.id)",
                (all_tags,))

    extra = len(set(nopo_id) - set(nopo_tags))
    cur.execute("SELECT count(*) FROM nopo")
    total = cur.fetchone()[0]
    return len(all_tags), len(pairs), extra, total


def main():
    dry = "--dry-run" in sys.argv
    rows, nopo_tags, problems = read_rows()
    n_pairs = sum(len(t) for t in nopo_tags.values())
    n_tags = len({t for ts in nopo_tags.values() for t in ts})
    print(f"노포 {len(rows)}곳, 태그 {n_tags}종, 노포-태그 연결 {n_pairs}개, "
          f"백년가게 {sum(r[9] for r in rows)}곳, 메뉴 키워드 {sum(r[11] is not None for r in rows)}곳, "
          f"카카오맵 ID {sum(r[15] is not None for r in rows)}곳")
    print(f"보강: 모범음식점 {sum(r[19] for r in rows)}곳, 착한가격업소 {sum(r[21] for r in rows)}곳, "
          f"식품안심업소 {sum(r[23] for r in rows)}곳, 관광공사 {sum(r[24] is not None for r in rows)}곳 "
          f"(주차 정보 {sum(r[25] is not None for r in rows)}곳), 메뉴정보 {sum(r[16] is not None for r in rows)}곳 "
          f"(그중 업종 {sum(r[17] == '업종' for r in rows)}곳)")
    if problems:
        print("문제가 있어 멈춥니다:")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    if dry:
        print("--dry-run: DB에는 넣지 않았습니다.")
        return

    url = database_url()
    host = urlparse(url).hostname
    print("접속:", host)
    conn = connect(url)
    try:
        n_tag, n_pair, extra, total = load(conn, rows, nopo_tags)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"완료: DB의 노포 {total}곳 (이번 적재 {len(rows)}곳), 태그 {n_tag}종, 연결 {n_pair}개")
    if extra:
        print(f"참고: CSV에 없는 노포 {extra}곳이 DB에 남아 있습니다 (지우지 않음).")


if __name__ == "__main__":
    main()
