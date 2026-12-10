# API 명세 (v1 초안)

프론트와 백엔드는 이 문서대로만 구현한다. 바꿀 땐 이 문서부터 PR로 고친다.
모든 경로는 `/api` 로 시작한다. 응답은 JSON. 로그인은 쿠키 세션.

v1에서 바꾼 것: 노포 객체를 Neon `dev`에 들어온 실제 데이터(434곳) 칸에 맞춤, 챗봇을 `docs/통합_기획서.md` 규칙(최대 4번 질문, 조건만 주고받기, 거리·넓힌 조건 표시, 우선순위 다시 추천, 사용 기록)에 맞춤. 코스·저장·도감은 12/14 사용자 테스트 뒤에 고친다.

## 상태
`GET /api/health` → `{"status": "ok", "db": "ok"}` ✅ 구현됨

## 노포 (규칙 기반, AI 안 씀)

### 노포 객체
```json
{ "id": 12, "name": "진로집", "category": "밥·국", "district": "중구", "dong": "대흥동",
  "address": "대전 중구 ...", "lat": 36.3268, "lng": 127.4251,
  "license_year": 1969, "years": 57, "tier": "전설",
  "menu": "두부두루치기",
  "tags": ["골목안", "뜨끈한국물"],
  "is_baekyeon": false,
  "kakao_place_id": "12345678",
  "walk_min": { "daejeon_station": 9, "sungsimdang": 4, "ballpark": 20 },
  "open_hours": "11:30~22:00 (준비 시간 15:00~16:30)", "closed_days": null, "parking": "불가" }
```

| 칸 | DB 칸 (`nopo`) | 규칙 |
|---|---|---|
| `category` | `category` | `밥·국` `고기` `면` `해산물` `중식` `주점` `분식` `제과` 8가지 |
| `dong` | `dong` | 동네 이름. 같은 이름의 가게(예: 청주식당 3곳)를 구분할 때 화면에 같이 보여 준다 |
| `license_year`, `years` | `license_date` | `years` = 올해 − 인허가 연도. 화면엔 "인허가 기준 ○○년" |
| `tier` | 계산 | `years` 30~39 `일반`, 40~49 `희귀`, 50 이상 `전설`, `status`가 `closed`면 `한정판` |
| `menu` | `menu_keyword` | 대표 메뉴. 없으면 `null` (업종 이름을 메뉴로 쓰지 않는다). 화면은 "메뉴: 확인 중" |
| `tags` | `tag`, `nopo_tag` | 태그 이름 목록 |
| `kakao_place_id` | `kakao_place_id` | 없으면 `null` (57곳). 화면은 카카오맵 링크를 숨긴다 |
| `walk_min` | `walk_min_*` | 대전역·성심당·야구장까지 걸어서 몇 분 |
| `open_hours`, `closed_days`, `parking` | 같은 이름 | 있는 곳만(약 40곳). 없으면 `null`. 없을 때 챗봇은 추측하지 않는다 |

목 데이터: `frontend/src/mocks/nopo.json` (위 모양으로 맞춘다)

### 목록
`GET /api/nopo?district=중구&dong=대흥동&category=밥·국&tag=해장&tag=골목안&near=daejeon_station&max_walk=15`
→ `[노포 객체]`

- 모든 조건은 선택. 같은 이름 조건을 여러 번 주면 모두 만족하는 곳만(`tag=해장&tag=골목안`).
- `near` = `daejeon_station` | `sungsimdang` | `ballpark`, `max_walk` = 분. 둘을 같이 주면 그 곳에서 걸어서 `max_walk`분 안쪽만.
- 정렬: `near`가 있으면 가까운 순, 없으면 오래된 순.
- 지도 필터 항목은 추후 정한다. 그때 이 조건을 고친다.

### 한 곳
`GET /api/nopo/{id}` → 노포 객체 1개 + `"similar": [노포 3개]` (태그가 많이 겹치는 순)

## 추천 챗봇 (AI ① 알아듣기 → 규칙 검색 → AI ② 말하기)
사용자가 **서술형**(`chat`) 또는 **객관식**(`choice`)을 고른다. 두 방식 모두 첫 답은 자유 입력이다. 노포 검색·순위·질문 고르기·보기 만들기·거리 계산은 규칙이 하고, AI는 말을 조건으로 바꾸고(AI ①) 답을 말하는(AI ②) 일만 한다.

서버는 대화를 저장하지 않는다. **응답의 `state`를 화면이 그대로 다음 요청에 돌려준다.** 대화 전체를 보내지 않아 AI ①에는 지금까지의 조건과 방금 한 말만 들어간다.

### 요청
`POST /api/chat`
```json
{ "session_id": "4f1c…",
  "mode": "chat",
  "message": "엄마가 옛날에 다니던 오래된 집이면 좋겠어요. 뜨끈한 국물로",
  "option_id": null,
  "state": { 직전 응답의 state. 첫 요청은 null } }
```
- `session_id`: 대화를 시작할 때 화면이 만든 임의의 값(UUID). 사용 기록을 묶는 데만 쓴다.
- `option_id`: 객관식 보기나 우선순위 버튼을 눌렀을 때 그 `id`. 있으면 **AI ①을 건너뛰고** 규칙이 바로 조건을 고친다. `message`에는 보기 글자를 넣는다(기록용).

### state (화면은 읽기만 하고 그대로 돌려준다)
```json
{ "from": { "name": "대전역", "lat": 36.3323, "lng": 127.4342, "said": true },
  "area": { "district": "동구", "dong": "정동" },
  "categories": ["밥·국"], "exclude_categories": ["주점", "고기"],
  "tags": ["뜨끈한국물"], "with": "부모", "min_years": 40, "max_walk_min": null,
  "asked": ["food", "mood"], "question_count": 3,
  "shown_ids": [12, 40, 77], "rejected_ids": [12],
  "priority": null }
```

### 응답 (공통: `type`, `message`, `state`, `examples`)
`message`는 AI ②가 충청도 말투로 쓴 1~2문장. `examples`는 화면 아래 질문 예시 버튼 글자(첫 질문과 추천 뒤에만).

```json
// 질문: 최대 4번 (첫 질문 포함). 객관식이면 options, 서술형이면 options 없음
{ "type": "question",
  "message": "대전역 근처에 맞는 집이 8곳 있어유. 국밥 쪽이 제일 많고, 55년 된 집도 있쥬. 뭐가 땡겨유?",
  "options": [ { "id": "food:국밥", "label": "국밥", "count": 4 },
               { "id": "food:설렁탕곰탕", "label": "설렁탕", "count": 2 },
               { "id": "any", "label": "상관없음" } ],
  "state": { … }, "examples": [] }

// 추천: 노포 3곳
{ "type": "result",
  "message": "찾아 놨어유. 어머님 모시고 맛있게 드셔유.",
  "widened_note": "딱 맞는 집이 2곳이라 음식 조건을 조금 넓혀서 채웠어유.",
  "items": [ { "nopo": { 노포 객체 },
               "reason": "세 곳 중 가장 오래된 집",
               "distance_m": 700, "walk_min": 11,
               "distance_from": { "name": "대전역", "kind": "said" },
               "widened": null } ],
  "state": { … }, "examples": ["첫 번째 좀 멀다", "국물 말고 다른 거", "다른 데 보여 줘"] }

// 다 넘겼을 때: 제일 중요한 것 묻기
{ "type": "priority", "message": "맞는 집은 다 보여 드렸어유. 뭐가 제일 중요해유? 그 순서대로 다시 골라 드릴게유.",
  "options": [ { "id": "by:distance", "label": "거리" }, { "id": "by:menu", "label": "메뉴" },
               { "id": "by:years", "label": "업력" }, { "id": "by:mood", "label": "분위기" } ],
  "state": { … } }

// 그 밖의 답: 출발지 묻기, 데이터에 없는 것, 대전 밖, 코스는 버튼으로, 목록 끝
{ "type": "reply", "message": "그건 지도 몰라유. 가기 전에 전화 한번 해 봐유", "state": { … } }

// 범위 밖 거절
{ "type": "refuse", "message": "제가 답변할 수 없는 질문입니다", "state": { … } }
```

### 규칙
- **추천으로 넘어가는 때:** 후보가 3곳 이하이거나, 질문을 4번 했거나, 더 물을 조건이 없을 때.
- **다음 질문:** 남은 후보를 보고 고른다(지역 → 음식 → 동행 → 업력 → 분위기 중 후보가 갈리는 것). 객관식 보기는 실제 남은 후보로 만들고 후보 수를 붙인다. 고른 뒤 결과가 0곳이 되는 보기는 만들지 않는다.
- **거리:** 말한 출발지(`from.said`)가 있으면 거기서, 없으면 동네 랜드마크에서 잰다. 대전역·성심당·야구장은 `walk_min_*`를 그대로 쓴다. 그 밖은 직선거리 × 1.3을 걷는 거리로, 분당 80m로 계산한다. 동네 랜드마크 좌표가 정해지기 전에는 그 동 노포들의 가운데 지점을 쓴다.
- **모자랄 때:** 딱 맞는 곳이 3곳보다 적으면 분위기 → 업력 → 거리 → 동네 → 음식 순으로 조건을 하나씩 풀어 채우고, 푼 조건을 `widened`에 적는다. "좀 멀다"라고 했으면 거리를 마지막에 푼다.
- **다시 추천:** 추천 뒤에 하는 말은 더 묻지 않고 바로 다시 추천한다. 싫다고 한 곳(`rejected_ids`)은 다시 보여 주지 않는다. "좀 멀다"는 그 집보다 가까운 곳만 찾는다.
- **다 넘겼을 때:** 딱 맞는 곳을 다 보여 줬는데 또 넘기면 `priority`를 보낸다. 고르면 걸어갈 만한 노포를 그 기준으로 한 번 줄 세우고(같으면 처음 말한 메뉴가 맞는 곳 먼저) 3곳씩 보여 준다. 추천 이유는 "가까운 순 1위 (14곳 중)". 목록이 끝나면 `reply`로 "이 근처 노포는 여기까지 다 보여 드렸어유. 조건을 바꿔 말하거나 지도에서 찾아 봐유."를 보내고 무작위로 다시 돌리지 않는다.
- **추천 이유:** 노포 객체에 있는 사실로만, 명사형으로 짧게. 없는 메뉴·연도·평점을 쓰지 않는다.
- **현위치:** GPS는 받지 않는다. "여기서 가까운 데"면 `reply`로 "지금 어디신지 말해 봐유".
- **대전 밖:** `reply`로 "지금은 대전만 알려 드려유". 노포와 관계없는 말은 `refuse`.

### 사용 기록 (기획서 6-2)
`/api/chat`을 부를 때마다 서버가 한 줄씩 남긴다. 화면이 따로 보내는 것은 없다.

| 남기는 것 | 값 |
|---|---|
| 대화 묶음, 순서 | `session_id`, 몇 번째 요청인지 |
| 방식 | `mode` |
| 입력 | 첫 입력과 방금 한 말, 고른 보기 `option_id` |
| 결과 | 응답 `type`, 추천한 노포 `id` 3개 |
| 토큰 | AI ①·② 입력·출력 토큰 수 |

- "끝까지 썼는지"는 그 `session_id`에 `result`가 한 번이라도 있는지로 본다.
- 이름·연락처·위치는 남기지 않는다. 표는 김채연 님이 `db/init/002_*.sql`로 만든다(`chat_log`).

## 도보 코스 (12/14 테스트 뒤에 고침, 지금은 v0)
`POST /api/course` 요청 `{ "nopo_ids": [1, 5] }`
→ `{ "stops": [{ "type": "nopo" | "spot", "name": "...", "lat": 0, "lng": 0 }], "walk_minutes": 25, "description": "..." }`

테스트 뒤에 고칠 것: 날씨·시간·동행·출발지 보내기, 정류지별 도착 시간·영업시간과 출처·걷는 길, "이 노포로 다른 코스 보기"(보여 준 곳 빼기), 인기 코스(`GET /api/courses/popular`), 날씨 문구(`GET /api/weather`).

## 로그인 (네이버·카카오·구글)
- `GET /api/auth/{provider}/login` → 제공사 로그인 화면으로 이동
- `GET /api/auth/{provider}/callback` → 로그인 처리 후 `/` 로 이동
- `GET /api/me` → `{ "id": 1, "nickname": "지호", "provider": "kakao" }` / 비로그인 `401`
- `POST /api/auth/logout`

## 찜·도감 (로그인 필요, 비로그인 `401`)
- `GET /api/favorites` → `[노포 객체]`
- `POST /api/favorites/{nopo_id}` / `DELETE /api/favorites/{nopo_id}`
- `GET /api/cards` → `[{ "nopo": {노포 객체}, "acquired_at": "2026-12-10T12:00:00Z" }]`
- `POST /api/cards/{nopo_id}` → 카드 획득

테스트 뒤에 고칠 것: 코스 저장(카카오 정책상 장소 ID·링크·검색어만), 도감 사진과 사진 종류(간판/메뉴), 찜한 노포와 비슷한 노포.

## 미정
- 동네 랜드마크 좌표 (김채연). 정해지기 전에는 동 노포들의 가운데 지점
- 코스의 볼거리(TourAPI) 데이터를 DB에 넣을지
- 지도 필터 항목
