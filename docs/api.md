# API 명세 (초안 v0)

프론트와 백엔드는 이 문서대로만 구현한다. 바꿀 땐 이 문서부터 PR로 고친다.
모든 경로는 `/api` 로 시작한다. 응답은 JSON. 로그인은 쿠키 세션.

## 상태
`GET /api/health` → `{"status": "ok", "db": "ok"}` ✅ 구현됨

## 노포 (규칙 기반, AI 안 씀)
`GET /api/nopo?district=중구&category=밥·국&tag=혼밥`
```json
[{ "id": 1, "name": "예시 국밥집", "category": "밥·국", "district": "중구",
   "address": "대전 중구 예시로 1", "lat": 36.3255, "lng": 127.4213,
   "license_year": 1985, "years": 41, "tier": "희귀", "tags": ["혼밥", "아침"] }]
```
- `tier`: 30~40년 `일반`, 40~50년 `희귀`, 50년+ `전설`, 폐업 `한정판`
- 목 데이터: `frontend/src/mocks/nopo.json`

`GET /api/nopo/{id}` → 위 객체 1개 + `"similar": [노포 3개]`

## 추천 챗봇 (AI)
사용자가 **대화형**(`chat`) 또는 **객관식**(`choice`)을 고른다. 두 방식 모두 후보 검색·순위는 규칙이 하고, AI는 말을 알아듣고 답하는 역할만 한다.

`POST /api/chat`
```json
// 요청 — 대화형: 지금까지의 대화를 매번 같이 보낸다
{ "mode": "chat", "messages": [
    { "role": "user", "content": "부모님이랑 중구에서 점심" },
    { "role": "assistant", "content": "조용한 곳이 좋으세요, 활기찬 곳이 좋으세요?" },
    { "role": "user", "content": "조용한 데" } ] }
// 요청 — 객관식: 첫 상황 문장 + 지금까지 고른 보기
{ "mode": "choice", "message": "부모님이랑 중구에서 점심", "answers": ["조용한 곳"] }

// 응답 — 대화형 이어가기
{ "type": "reply", "message": "드시고 싶은 음식이 있으세요?" }
// 응답 — 객관식 질문 (최대 3번)
{ "type": "question", "question": "어떤 음식이 좋으세요?", "options": ["국밥", "면", "고기"] }
// 응답 — 추천 단계
{ "type": "result", "items": [{ "nopo": {노포 객체}, "reason": "DB 사실만으로 쓴 이유" }] }
// 응답 — 거절
{ "type": "refuse", "message": "제가 답변할 수 없는 질문입니다" }
```

## 도보 코스
`POST /api/course` 요청 `{ "nopo_ids": [1, 5] }`
→ `{ "stops": [{ "type": "nopo" | "spot", "name": "...", "lat": 0, "lng": 0 }], "walk_minutes": 25, "description": "..." }`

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

## 미정
- 챗봇 대화 상태를 서버에 둘지, 매 요청에 `messages`/`answers` 로 다 보낼지 (초안은 후자)
- 대화형에서 추천으로 넘어가는 시점 (조건이 충분할 때 / 최대 턴 수)
- 코스의 볼거리(TourAPI) 데이터를 DB에 넣을지
