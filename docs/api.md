# API 명세 (v1 초안)

프론트와 백엔드는 이 문서대로만 구현한다. 바꿀 땐 이 문서부터 PR로 고친다.
모든 경로는 `/api` 로 시작한다. 응답은 JSON. 로그인은 쿠키 세션.

**이 문서에는 주고받는 칸 이름과 모양만 적는다.** 어떤 순서로 고르는지 같은 규칙은 `docs/통합_기획서.md`를 따르고, 해당 장만 적어 둔다. 규칙이 바뀌면 기획서만 고치고, 칸이 생기거나 이름이 바뀔 때만 이 문서를 고친다.

## 상태
`GET /api/health` → `{"status": "ok", "db": "ok"}` ✅ 구현됨

## 노포 (규칙 기반, AI 안 씀)

### 노포 객체
```json
{ "id": 12, "name": "진로집", "category": "밥·국", "district": "중구", "dong": "대흥동",
  "address": "대전 중구 ...", "lat": 36.3268, "lng": 127.4251,
  "license_year": 1969, "years": 57, "tier": "전설",
  "menu": "두부두루치기",
  "menus": [ { "name": "두부두루치기(소)", "price": 13000, "is_main": true } ],
  "menus_source": "네이버플레이스", "menus_checked_on": "2026-12-11",
  "tags": ["골목안", "뜨끈한국물"],
  "is_baekyeon": false,
  "good_price": { "menu": "두루치기 9,000원" },
  "hygiene": "모범음식점",
  "kakao_place_id": "12345678",
  "walk_min": { "daejeon_station": 9, "sungsimdang": 4, "ballpark": 20 },
  "photos": { "out": "/api/nopo/12/photos/out?v=…", "menu": "…" },
  "open_hours": "11:30~22:00", "closed_days": null, "parking": "불가" }
```

| 칸 | DB (`nopo`) | 값 |
|---|---|---|
| `category` | `category` | `밥·국` `고기` `면` `해산물` `중식` `주점` `분식` `제과` |
| `years`, `license_year` | `license_date` | `years` = 올해 − 인허가 연도 |
| `tier` | 계산 | `일반` `희귀` `전설` `한정판` (기준: 기획서 4-3 노포 도감) |
| `menu` | `menu_keyword` | 없으면 `null` |
| `menus` | `nopo_menu` 표 (`sort_order` 순) | 상세 화면 메뉴 탭용. `price`는 원, 없으면 `null`. 메뉴 자료가 없는 가게는 `[]` |
| `menus_source`, `menus_checked_on` | `nopo_menu.source`, `checked_on` | 메뉴 출처와 확인한 날짜. `menus`가 비면 `null` |
| `tags` | `tag`, `nopo_tag` | 태그 이름 목록 |
| `good_price` | `is_good_price`, `good_price_menu` | 착한가격업소면 `{ "menu": "메뉴와 가격" }`, 아니면 `null` |
| `hygiene` | `is_model_restaurant`, `is_food_safe` | `"모범음식점"` `"안심식당"` `null` |
| `kakao_place_id` | `kakao_place_id` | 없으면 `null` |
| `walk_min` | `walk_min_*` | 분 (실제 걷는 길 ÷ 80m/분, `pipeline/make_walks.py`) |
| `photos` | `card_photo` 표 | 이용자들이 도감에 올린 사진 중 종류별로 가장 최근 것. 없으면 `{}` (12/16 김채연). 목록의 작은 사진용. 모든 사진은 아래 `GET /api/nopo/{id}/photos` |
| `open_hours`, `closed_days`, `parking` | 같은 이름 | 없으면 `null` |

목 데이터: `frontend/src/mocks/nopo.json` (위 모양으로 맞춘다)

### 목록
`GET /api/nopo?district=중구&dong=대흥동&category=밥·국&tag=해장&tag=골목안&near=daejeon_station&max_walk=15` → `[노포 객체]`

- 모든 조건은 선택. 같은 조건을 여러 번 주면 모두 만족하는 곳만.
- `near` = `daejeon_station` `sungsimdang` `ballpark`, `max_walk` = 분.

### 한 곳
`GET /api/nopo/{id}` → 노포 객체 + `"similar": [노포 3개]`

`GET /api/nopo/{id}/photos/{out|menu}` → 이용자가 올린 사진 중 그 종류의 가장 최근 것. 로그인 없이도 보이고, 누가 올렸는지는 알리지 않는다

`GET /api/nopo/{id}/photos` → 이용자들이 이 가게에 올린 사진 모두 (최근 것부터, 최대 30장). 상세 화면의 사진 줄에서 옆으로 넘겨 본다 (12/22 팀 확인)
```json
[ { "kind": "out",  "url": "/api/nopo/12/photos/out/0?v=1766300000", "date": "2026-12-20" },
  { "kind": "menu", "url": "/api/nopo/12/photos/menu/0?v=1766200000", "date": "2026-12-19" },
  { "kind": "out",  "url": "/api/nopo/12/photos/out/1?v=1766100000", "date": "2026-12-17" } ]
```
- `kind`: `out`(가게) `menu`(메뉴). `date`: 올리거나 바꾼 날 (`card_photo.updated_at`).
- 누가 올렸는지(`user_id`, 닉네임)는 주지 않는다. 사진이 없으면 `[]`.

`GET /api/nopo/{id}/photos/{out|menu}/{n}` → 그 종류에서 n번째로 최근 사진 (0 = 가장 최근, `…/photos/{out|menu}`와 같다). 없으면 `404`
- `card_photo`는 사람마다 가게·종류별로 한 장이라 사진 번호가 따로 없다. 그래서 최근 순서(n)로 고른다. 새 사진이 올라오면 순서가 밀리니 주소의 `?v=`(올린 시각)로 바뀐 것을 알아본다.

- 부적절한 사진은 팀이 DB(`card_photo`)에서 직접 지운다. 지우면 목록에서 바로 빠진다. 이미 본 사람의 브라우저에는 최대 1시간 남을 수 있다 (12/22 팀 결정)

## 추천 챗봇
규칙: 기획서 **4-1 챗봇**, **5-1 입력 → 처리 → 결과**(추천 전·후, 다 넘겼을 때), **5-2 ④ 기준별 추천**과 예상 거리의 기준, **5-4 예외 상황**.

서버는 대화를 저장하지 않는다. 응답의 `state`를 화면이 그대로 다음 요청에 돌려준다.

### 요청
`POST /api/chat`
```json
{ "session_id": "4f1c…", "mode": "chat", "message": "대전역인데 해장할 데", "option_id": null, "state": null }
```

| 칸 | 값 |
|---|---|
| `session_id` | 대화를 시작할 때 화면이 만든 UUID |
| `mode` | `chat`(서술형) `choice`(객관식) |
| `message` | 입력한 말. 버튼을 눌렀으면 버튼 글자 |
| `option_id` | 보기·우선순위 버튼의 `id`. 말로 했으면 `null` |
| `state` | 직전 응답의 `state`. 첫 요청은 `null` |
| `forecast` | 화면이 Open-Meteo에서 받은 날짜별 예보. `{ "2026-12-17": { "code": 61, "hi": 6, "lo": 1, "pop": 70 } }` (날씨 코드, 최고·최저 기온, 강수확률). 16일까지. 없으면 계절로 짐작한다 |
| `course_start` | 코스를 본 뒤 출발지를 말했으면 `true`. 추천을 다시 하지 않고 `start`로 답한다 (없으면 `false`) |

### state (화면은 읽지 않고 그대로 돌려준다)
```json
{ "from": { "name": "대전역", "lat": 36.3323, "lng": 127.4342, "said": true },
  "area": { "district": "동구", "dong": "정동" },
  "categories": ["밥·국"], "exclude_categories": ["주점"], "tags": ["해장"],
  "with": "부모", "min_years": null, "max_walk_min": null,
  "asked": ["food"], "question_count": 2,
  "shown_ids": [12, 40, 77], "rejected_ids": [12], "priority": null }
```

### 응답
모든 응답에 `type`, `message`(챗봇 말), `state`가 있다. `examples`는 질문 예시 버튼 글자(없으면 `[]`).

| `type` | 언제 | 더 있는 칸 |
|---|---|---|
| `question` | 다음 질문 | `options` (글로 쓰는 중에도 보냄. 화면은 고르기일 때만 보여 줌) |
| `result` | 노포 1~3곳 추천 (딱 맞는 곳이 2곳이면 2곳만, 까닭은 `widened_note`) | `items`, `widened_note` |
| `priority` | "뭐가 제일 중요해유?" | `options` |
| `reply` | 출발지 묻기, 데이터에 없는 것, 대전 밖, 목록 끝, 인사, 추천한 집의 가격·업력·별점 답 (`chat_answers.py`, AI 안 씀) | 없음 |
| `start` | 코스 출발지를 찾음 | `start` (`name`, `lat`, `lng`. 대전역·성심당·볼파크는 좌표 대신 `key`) |
| `refuse` | 범위 밖 | 없음 (`message`는 "그건 제가 잘 모르겠어유. 대전 노포 찾는 건 자신 있으니께 그거 물어봐 줘유.") |

```json
// question
{ "type": "question", "message": "…뭐가 땡겨유?",
  "options": [ { "id": "food:국밥", "label": "국밥", "count": 4 }, { "id": "any", "label": "상관없음" } ],
  "state": { … }, "examples": [] }

// result
{ "type": "result", "message": "찾아 놨어유.", "widened_note": null,
  "items": [ { "criterion": { "key": "distance", "label": "걷기 귀찮다면" },
               "nopo": { 노포 객체 },
               "reason": "후보 중 가장 가까운 집",
               "distance_m": 300, "walk_min": 5,
               "distance_from": { "name": "대전역", "kind": "said" },
               "widened": null } ],
  "state": { … }, "examples": ["첫 번째 좀 멀다", "국물 말고 다른 거", "다른 데 보여 줘"] }

// priority
{ "type": "priority", "message": "뭐가 제일 중요해유?",
  "options": [ { "id": "by:distance", "label": "거리" } ], "state": { … } }
```

| 칸 | 값 |
|---|---|
| `options[].id` | 보기는 `food:국밥`처럼 `종류:값`, `any`(상관없음), `other`(그 외 직접 입력) |
| `options[].count` | 그 보기를 고르면 남는 후보 수 |
| question `left` | 지금 조건에 맞는 집 수. 화면이 왜 더 묻는지 알려 줄 때 쓴다 (3곳 이하면 묻지 않고 추천) |
| `criterion.key` | `distance` `price` `hygiene` `years` `menu`. "뭐가 제일 중요해유?"로 줄 세운 목록이거나, 출발지를 몰라 거리로 고를 수 없어 채운 집이면 `criterion`은 `null` |
| `criterion.label` | 화면에 그대로 보여 줄 멘트 ("걷기 귀찮다면" 등, 기획서 5-2 ④). 말한 곳에 그 음식이 없으면 "음식이 중요하다면"(같은 음식, 다른 동네)과 "거리가 중요하다면"(근처의 다른 음식). 손님이 "거리가 중요해"·"음식이 중요해"라고 고르면 그쪽만 |
| `distance_from.kind` | `said`(말한 출발지) `landmark`(동네 랜드마크) |
| `dish` | 대표 메뉴는 아니지만 메뉴판에 있어서 고른 음식 (`"손칼국수"` 등). 대표 메뉴로 골랐으면 `null` |
| `widened` | 넓힌 조건 이름 (`"음식"` 등). 안 넓혔으면 `null` |
| priority `options[].id` | `by:distance` `by:price` `by:hygiene` `by:menu` `by:years` `by:mood` |
| `state.priority` | 고른 기준. 말로 둘 이상 말하면 `menu+mood`처럼 잇는다 |

### 내 취향 반영 (12/14 김채연)
로그인 쿠키가 있으면 서버가 마이페이지 정보를 추천 점수에 넣는다. 화면이 따로 보내는 것은 없다.
- 내가 별점 **2점 이하** 준 집은 추천하지 않는다.
- 기준별로 고를 때 걷는 시간에서 '취향 점수(분)'를 빼 준다: 취향 태그(취향 설정·찜·다녀온 곳·별점 4점 이상 준 집, `GET /api/me`의 `taste.tags`)가 겹치면 겹친 태그 하나에 2분(최대 6분), 자주 가는 동네 태그면 2분, 인기(찜 수·평균 별점)는 `priority`에서 `likes`가 앞일수록 크게 본다.
- 걷는 시간을 20분 이상으로 고르면 '걷기 귀찮다면' 카드를 맨 뒤에 둔다(고르는 집은 같다). "가까운 데"·"좀 멀다"라고 말했으면 맨 앞, 조건을 넓혀 채운 집이 있으면 딱 맞는 집들 중 맨 뒤.
- '걷기 귀찮다면'은 가장 가까운 집에서 5분 안쪽 집들 중에서만 취향 점수로 고른다. 가장 가까운 집이 아니면 이유가 "가까운 집 중 내 취향·인기에 맞는 집"이 된다.
- `priority`의 거리·가격 순서는 대화에서 말한 기준 다음, 위생 앞에 온다.
- `reason` 끝에 ` · 내 취향 #얼큰한국물`, ` · 별점 4.5 (3명)`, ` · 찜 5명` 중 하나가 붙을 수 있다.
- 평균 별점은 후기 2개 이상일 때만 쓴다. 로그인 안 했으면 찜 수·평균 별점만 쓴다.

### 사용 기록
`/api/chat`을 부를 때마다 서버가 남긴다. 화면이 따로 보내는 것은 없다. 무엇을 남기는지는 기획서 **6-2**.
표: `chat_log` (김채연, `db/init/002_*.sql`). `session_id`, 순서, `mode`, `message`, `option_id`, 응답 `type`, 추천 노포 id 3개, 토큰 수, 시각.

## 도보 코스 (12/14 테스트 뒤에 고침, 지금은 v0)
`POST /api/course` 요청 `{ "nopo_ids": [1, 5] }`
→ `{ "stops": [{ "type": "nopo" | "spot", "name": "...", "lat": 0, "lng": 0 }], "walk_minutes": 25, "description": "..." }`

## 로그인 (카카오)
- `GET /api/auth/kakao/login` → 카카오 로그인 화면으로 이동 (아직 안 만듦)
- `GET /api/auth/kakao/callback` → 로그인 처리 후 `/` 로 이동
- `GET /api/me` → `{ "id": 1, "nickname": "지호", "provider": "kakao" }` / 비로그인 `401`
- `POST /api/auth/logout` (구현됨, 마이페이지)

## 찜·도감 (로그인 필요, 비로그인 `401`)
- `GET /api/favorites` → `[마이 노포]` (찜한 순, 최신 먼저)
- `POST /api/favorites/{nopo_id}` / `DELETE /api/favorites/{nopo_id}` → `{ "nopo_id": 20, "on": true, "likes": 3 }`
- `GET /api/cards` → `[마이 노포]` (다녀온 곳 = 도감 카드, 최신 먼저). 찜·카드 목록에는 내 후기가 있는지 `reviewed`도 준다
- `POST /api/cards/{nopo_id}` → 카드 획득 / `DELETE /api/cards/{nopo_id}` → 취소 (응답은 찜과 같음. 그 집에 쓴 후기가 있으면 `409`)
- `GET /api/cards/photos` → `{ "20": { "out": "/api/cards/20/photos/out?v=…", "menu": "…" } }` 내가 올린 카드 사진 (12/16 김채연, `card_photo` 표)
- `PUT /api/cards/{nopo_id}/photos` (multipart `out`·`menu` 중 한 장이나 두 장, JPG·PNG·WEBP, 한 장 500KB까지. 화면에서 720px JPEG로 줄여 올림) → 그 카드의 사진 주소. 카드가 없으면 함께 만들고, 있으면 사진만 바꾼다. 저장하기 전에 AI가 가게·메뉴 사진이 맞는지 보고, 아니면 `422`와 손님에게 보일 말(`detail`)을 준다 (12/17 김채연, `agent/photo.py`. AI를 못 쓰면 그냥 통과)
- `GET /api/cards/{nopo_id}/photos/{out|menu}` → 내가 올린 사진(올린 사람만). 모두에게 보이는 주소는 `/api/nopo/{id}/photos`. 카드를 지우거나 탈퇴하면 사진도 지워진다
- `GET /api/likes?ids=20&ids=1` → `{ "20": { "likes": 3, "saved": true } }` 하트 옆 숫자(찜한 사람 수). 로그인 없이도 됨, `saved`는 로그인했을 때만 true
- `GET /api/scores` → `{ "20": { "likes": 3, "avg": 4.5 | null, "reviews": 2 } }` 노포지도 정렬용 찜 수·평균 별점 (12/16 김채연). 찜도 후기도 없는 노포는 빠진다. 로그인 없이도 됨
- 마이 노포: `{ "id", "name", "category", "district", "dong", "license_year", "years", "tags": [...], "likes", "saved", "visited" }`
  (12/14 김채연: 마이페이지 목록용으로 노포 객체보다 가볍게 바꿈. 상세는 `GET /api/nopo/{id}`)

## 마이페이지 (12/14 김채연, 로그인 필요, 비로그인 `401`)
DB: `users.nickname`, `user_avatar`, `user_pref`, `rec_history` (`db/init/006_mypage.sql`). 탈퇴하면 CASCADE로 모두 지워진다. 후기(`review`)만 '탈퇴한 사용자' 계정으로 옮겨 남긴다.
- `GET /api/me` → 내 정보 + 노포 취향
  ```json
  { "id": 1, "nickname": "채연", "provider": "kakao", "joined": "2026-12-14", "days": 1,
    "avatar_url": "/api/me/avatar?v=1797229901",
    "counts": { "favorites": 3, "visited": 1, "history": 1, "courses": 1 },
    "pref": { "tags": ["얼큰한국물"], "priority": ["likes", "distance", "price"], "areas": ["대전역근처"] },
    "taste": { "label": "#얼큰한국물 · #반주하기좋은 파", "tags": [{ "tag": "얼큰한국물", "score": 14 }],
               "areas": [{ "tag": "성심당근처", "score": 4 }],
               "based_on": { "favorites": 3, "visited": 1, "history": 1, "pref_tags": 1 } } }
  ```
  취향 점수: 찜·다녀온 곳의 태그 2점, 별점 4점 이상 준 노포와 취향 설정에서 고른 태그 3점 (영업상태 태그 제외)
- `PATCH /api/me` `{ "nickname": "1~20자" }` → 내 정보
- `DELETE /api/me` → 탈퇴 (계정·사진·취향·기록·찜·도감 삭제, 쿠키 지움. 후기는 '탈퇴한 사용자'로 남음)
- `PUT /api/me/avatar` (multipart `file`, JPG·PNG·WEBP, 300KB까지. 화면에서 256px JPEG로 줄여 올림) → 내 정보
- `GET /api/me/avatar` → 사진 / `DELETE /api/me/avatar` → 내 정보
- `GET /api/me/pref/options` → `{ "tags": [{ "tag", "count" }], "areas": [{ "tag": "성심당근처", "count": 37 }] }`
- `PUT /api/me/pref` `{ "tags": [최대 10], "priority": ["distance","price","likes" 순서], "areas": [최대 5] }`
  `priority` = 추천 3곳이 취향을 다 못 맞출 때 먼저 볼 순서 (거리·가격·찜 수). 챗봇 반영은 "추천 챗봇 · 내 취향 반영"
- `GET /api/me/history` → `[{ "id", "asked": "대전역 · 국밥 · 20분 안", "created_at", "nopo": [마이 노포] }]` (최근 30개)
- `POST /api/me/history` `{ "asked": "조건 한 줄, 300자까지", "nopo_ids": [1, 2, 3] }` 로그인한 사람이 추천 카드를 받으면 화면이 남김. 손님이 쓴 문장은 보내지 않고 알아들은 조건만. 최근 30개만 보관
- `DELETE /api/me/history?id=3` (id 없으면 전부)
- `GET /api/me/courses` → `[{ "id", "nopo_id", "spots": ["으능정이 문화의거리"], "start": "" }]` 저장한 코스, 최근 것부터. `spots`는 들르는 순서이고 `frontend/src/mocks/spots.json`의 이름, `start`는 `sungsimdang`·`daejeon_station`·`ballpark` 또는 빈칸. 인기 코스를 저장하면 `spots`가 `["인기코스:ss-1"]`처럼 코스 이름표 하나다 (`frontend/src/mocks/courses.json`의 id)
- `POST /api/me/courses` `{ "nopo_id", "spots": [1~5개], "start" }` → `{ "id" }` (같은 코스면 있던 id, 100개까지)
- `DELETE /api/me/courses/{id}`
- 후기(별점) (`db/init/007_review.sql`, 한 사람이 한 노포에 하나. 다시 쓰면 고침)
  - `GET /api/reviews/{nopo_id}` → `{ "nopo_id", "avg": 4.5 | null, "count": 2, "mine": { "stars", "body" } | null, "items": [{ "nickname", "stars", "body", "date", "mine" }] }` (로그인 없이도 됨, 글 있는 후기 최근 20개, 숨긴 후기 제외)
  - `PUT /api/reviews/{nopo_id}` `{ "stars": 1~5, "body": "200자까지(선택)" }` → 위와 같음 / `DELETE /api/reviews/{nopo_id}` → 위와 같음
- 로그인 쿠키: `nopo_uid` (서명, httponly). 소셜 로그인 콜백도 이 쿠키를 만들면 된다
- 로컬 테스트 로그인: `GET /api/auth/config` → `{ "dev_login": true }`, `POST /api/me/dev-login` `{ "nickname" }`. **`DEV_LOGIN=1`일 때만** 열림, 배포에는 넣지 않는다

## 문의 게시판 (초안, 팀 확인 전 · 아직 구현 안 됨)
마이페이지 → 고객센터 → 문의하기. 이용자가 글을 올리면 팀이 답글을 단다. 글 하나에 답글은 하나다.
DB: 새 표 `inquiry` (`db/init/`의 새 번호 파일, 김채연). 필요한 칸: `id`, `user_id`, `kind`, `title`, `body`, `secret`, `hidden`(신고받아 팀이 숨긴 글), `created_at`, `reply`, `replied_at`
- 문의 객체
  ```json
  { "id": 7, "kind": "가게 정보", "title": "영업시간이 바뀌었어유", "body": "저녁에 갔는데 일찍 닫았어유.",
    "secret": false, "mine": true, "nickname": "채연", "date": "2026-12-28",
    "replied": true, "reply": { "body": "확인해서 고쳐 둘게유.", "date": "2026-12-29" } }
  ```
  - `kind`는 `가게 정보`·`사진·후기`·`오류`·`내 정보`·`기타` 중 하나
  - `replied`는 답글이 달렸는지(화면의 '답변 완료'/'답변 대기'). `reply`는 답글이 없으면 `null`
  - **남이 쓴 비밀글**은 `title`·`body`·`nickname`·`reply`를 `null`로 준다. 가리는 일은 화면이 아니라 서버가 한다
- `GET /api/inquiries` → `[문의]` 최근 것부터. 내 글은 모두, 남의 글은 최근 50개, 숨긴 글 제외. 로그인 없이도 됨(이때 `mine`은 모두 false)
- `POST /api/inquiries` `{ "kind", "title": "1~40자", "body": "1~500자", "secret": false }` → 위 목록과 같음. 로그인 필요(`401`), 칸이 틀리면 `422`, 한 사람이 하루 5개를 넘기면 `429`
- `DELETE /api/inquiries/{id}` → 위 목록과 같음. 내 글만 지울 수 있고, 없거나 남의 글이면 `404`. 답글도 같이 지워진다
- 고치기는 없다. 지우고 다시 쓴다
- 답글: API를 만들지 않는다. 팀이 DB의 `reply`·`replied_at`에 직접 적는다(부적절한 사진을 지울 때와 같은 방식)
- 탈퇴하면 문의와 답글도 지워진다(CASCADE). 후기와 달리 남기지 않는다. 개인정보가 적혀 있을 수 있어서다

팀이 정할 것
- 위의 숫자(하루 5개, 최근 50개)와 탈퇴하면 지우는 규칙이 괜찮은지
- 답글을 누가, 얼마나 자주 확인하고 달지 (새 글 알림은 없다)
- 배포 전에 개인정보처리방침에 '문의' 항목을 더한다 (모으는 것, 공개 범위, 보관 기간)

## 홈 날씨
- `GET /api/weather?code=55&temp=4.6` → `{ "slot": "2026-12-17-11", "line": { "menu": "동태찌개", "text": "손 시린 날엔 동태찌개 앞에 앉아야쥬." } | null, "why": "" }`
  날씨는 화면이 Open-Meteo에서 받아 `code`(weather_code)와 `temp`(기온)로 보낸다. AI가 하루 4번(7·11·17·21시) 새로 쓰고, 같은 시간대에 날씨가 같으면 모두 같은 문구다. `line`이 null이면(까닭은 `why`) 화면이 정해 둔 문구를 쓴다.

## 미정
- 코스, 인기 코스, 코스 저장 API (테스트 뒤)
- 동네 랜드마크 좌표 (김채연)
- 지도 필터 항목
