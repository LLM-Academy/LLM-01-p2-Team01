# pipeline — 노포 데이터 정제·적재 (담당: 김채연)

## 지금 DB에 넣는 데이터
| 파일 | 내용 |
|---|---|
| `data/대전_노포_정제.csv` | 확정 노포 **434곳** (인허가 30년 이상, 영업 중, 프랜차이즈 제외. 30년 미만 백년가게 8곳·폐업 의심 8곳·사람 확인 39곳 제외) |
| `data/대전_노포_태그.csv` | 노포별 태그·영업시간·도보 시간 |
| `data/대전_노포_보강.csv` | 공공데이터 보강: 모범음식점 34곳, 착한가격업소 35곳(메뉴·가격), 관광공사 TourAPI 40곳(주차·영업시간·메뉴), 식품안심업소 1곳, 상가정보 2026 업종 428곳, 메뉴정보 434곳 |

분류는 `db/init/001_init.sql`의 8개(밥·국, 고기, 면, 중식, 해산물, 주점, 분식, 제과)만 씁니다.

## DB에 넣기
```bash
# 저장소 루트 .env 에 DATABASE_URL = Neon dev 브랜치 direct 주소(-pooler 없는 것)
python pipeline/load_nopo.py --dry-run   # 넣을 내용과 문제만 확인
python pipeline/load_nopo.py             # 적재
```
- 순서: `db/init/001_init.sql` → `002_nopo_source_id.sql` → `003_nopo_detail.sql` → `004_nopo_public_info.sql` 실행 → 적재. **dev에서 확인한 뒤 같은 스크립트로 production**에 넣습니다.
- 다시 돌려도 됩니다. 노포는 `source_id`(인허가 관리번호)로 갱신하므로 `nopo.id`와 찜·도감이 유지됩니다.
- 넣는 것
  - `nopo`: 이름·분류·구·동·주소·좌표·인허가일자·신뢰도·백년가게, 메뉴 키워드(288곳), 성심당·대전역·볼파크까지 도보(분, 실제 걷는 길 ÷ 80m/분, `make_walks.py`)
  - `tag`·`nopo_tag`: 태그 57종(`#` 없이). 업력·백년가게·가게 모습·위치·분위기·메뉴 태그만 둡니다. 짐작으로 붙이던 추정 태그, `#고향이름`, 영업시간 태그는 12/10 팀 결정으로 뺐습니다.
  - `nopo.kakao_place_id`: 카카오맵 장소 ID (`match_kakao.py`가 이름·거리로 '일치' 판정한 곳). 화면에서 `https://place.map.kakao.com/{id}` 로 연결하면 카카오맵의 최신 영업시간을 볼 수 있습니다.
  - 공공데이터 보강 (004): `menu_info`·`menu_source`는 434곳 모두 있습니다. **`menu_source = '업종'`(129곳)은 메뉴가 아니라 가게 종류**(백반/한정식, 중국집 등)라서 추천 이유에서 "대표 메뉴 ○○"가 아니라 "○○집"이라고 말합니다. 메뉴 가격은 2026년 기준인 `good_price_menu`(착한가격업소)만 보여 줍니다. 주차(`parking`)는 관광공사에 있는 35곳만 있고 나머지는 NULL(모름)입니다.
- 아직 안 넣는 것: 영업시간(118곳만 있고 2021 무렵 자료). 필요해지면 새 번호 SQL로 추가합니다.
- DB 드라이버: 팀 표준 `psycopg`, 없으면 `pg8000`(순수 Python)으로 접속합니다.

## 정제 스크립트 (CSV를 다시 만들 때)
원본 공공데이터(약 110MB: 인허가 API JSON, 소진공 상가정보 2015·2026, 구청 음식점 현황, 버스정류장, 전통시장, 국가유산, 모범음식점, 착한가격업소, TourAPI, 식품안심업소)는 용량 때문에 저장소에 올리지 않고 김채연 로컬 폴더에 있습니다. 스크립트는 그 폴더에서 실행합니다.

```bash
python -I make_additions.py 대전_20년이상_음식점제과점_전체구.csv 참고_노포최종에서_제외된곳.csv 대전_노포_추가.csv 보류_술집후보20.csv  # 백년가게 보강·술집 복원
python -I refine_nopo.py 대전_노포_최종.csv . 대전_노포_추가.csv  # → 정제.csv(확정), 검수목록.csv, 참고_정제_제외.csv
python -I add_bus_stops.py 대전_노포_정제.csv 대전_버스정류장_20250424.csv
python -I make_tags.py                                            # → 대전_노포_태그.csv
python make_enrich.py                                             # → 대전_노포_보강.csv (모범음식점·착한가격업소·TourAPI·식품안심업소·상가정보 업종)
```
실행 뒤 `대전_노포_정제.csv`, `대전_노포_태그.csv`, `대전_노포_보강.csv`를 `pipeline/data/`로 복사합니다.

## 실제 걷는 길 (노포·명소·인기 코스가 바뀌면 다시)
```bash
python pipeline/make_walks.py <길데이터.json>        # 파일이 없으면 OpenStreetMap 에서 받아 저장 (약 36MB, 저장소에는 올리지 않음)
python pipeline/make_walks.py <길데이터.json> --db   # DB 의 walk_min_* 도 바꿈 (배포 앱에 바로 보임)
```
- 만드는 것: `frontend/src/mocks/walks.json`·`course_walks.json`(코스 선·시간), `data/대전_노포_태그.csv`의 도보(분) 세 칸. `make_tags.py`를 다시 돌려 이 CSV를 덮었으면 이것도 다시 돌립니다.
- 기준 장소는 `frontend/src/lib/shared.js`의 `LMS`(38곳, 지하철역 위치는 OpenStreetMap). 바꾸면 이것을 다시 돌립니다.
- 지하철역·대학교 `○○근처` 태그: `python pipeline/add_near_tags.py --db`. CSV에는 없고 DB에만 있어, `load_nopo.py`로 DB를 다시 채운 뒤에는 다시 돌립니다.
- 들를 명소 `frontend/src/mocks/spots.json`은 `python pipeline/make_spots.py <tour.json> <osm.json> <시장.csv> <국가유산.csv>`로 만듭니다. 출처는 TourAPI·OpenStreetMap·전통시장표준데이터·국가유산청이고 명소마다 `s`에 적혀 있습니다. 카카오 검색 결과는 저장할 수 없어 쓰지 않습니다.
- `m`이 붙은 동네 공원·도서관은 근처에 들를 곳이 2곳이 안 되는 노포에만 씁니다. 명소 이름은 저장한 코스가 찾는 열쇠라 바꾸지 않습니다.
- 길 데이터 © OpenStreetMap contributors (ODbL). 화면의 출처 표시를 지우지 않습니다.

## 카카오맵 장소 ID (정제 CSV가 바뀌면 다시)
```bash
python pipeline/match_kakao.py <검수표를 둘 폴더>   # KAKAO_REST_API_KEY 필요 (카카오맵 사용 설정 ON)
```
- 저장소에는 `data/대전_노포_카카오ID.csv`(노포ID·장소ID·매칭 결과)만 둡니다. 카카오 쪽 이름·주소가 들어간 `검수표_카카오매칭.csv`는 카카오 운영정책(데이터 복제·저장 제한) 때문에 로컬에서만 씁니다.
- '확인필요'·'없음'은 폐업·이전·상호 변경일 수 있어 사람이 카카오맵에서 확인합니다.
