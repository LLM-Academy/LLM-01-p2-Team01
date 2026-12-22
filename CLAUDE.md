# CLAUDE.md — 오늘의 노포 팀 개발 규칙

이 파일은 팀원 4명의 AI(Claude 등)가 공통으로 읽는 규칙이다. 기획 상세는 `docs/통합_기획서.md`를 먼저 본다. README와 다르면 통합 기획서를 따른다.

## 프로젝트 한 줄
상황 한 문장 → 대화형 또는 객관식(사용자 선택) → 대전 노포 최대 3곳 추천(딱 맞는 곳만 · 이유·도보 코스·도감). MVP 범위: **대전 전체(5개 구)**, 확정 노포 431곳.
MVP에 없는 기능(리뷰 커뮤니티, 대중교통 경로, AI 일러스트 등)은 요청받기 전에 만들지 않는다.

## 화면 구성 (12/14, 통합 기획서 "12/14에 정한 것")
- 하단 메뉴는 `노포지도 · 코스 · 홈 · 도감 · 마이페이지` **5개**다. 홈은 가운데에 둥글게 튀어나온 버튼이다. 챗봇은 따로 탭이 없고 홈 안에 있다("채팅하기"를 누르면 홈 배경 위에서 대화).
- 마이페이지 탭은 로그인한 사용자에게 내 정보·노포 취향·저장한 노포·추천 기록을 보여 준다. 로그인 전에는 시연용 예시 화면(`frontend/public/demo/mypage.html`)을 보여 준다.
- 찜 목록은 노포지도의 "♥ 찜한 곳"에 둔다. 도감 화면에는 두지 않는다.
- 도감 카드는 **앞면 달수, 뒷면 메뉴 사진**이다. 가게 사진이나 메뉴 사진을 올리면(한 장만 있어도 됨) 확인 뒤 발급한다. 메뉴 사진이 없으면 뒷면에 가게 사진이 들어간다. 책(메뉴별·구별·타이틀별 도감 15권)마다 스페셜 달수가 서로 다른 집에 한 집씩 있고, 책을 채우면 달수 옷이 열린다.
- 이용자가 도감에 올린 사진은 모든 사용자에게 보인다. 지도 목록에는 노포마다 **가장 최근 것**, 상세 카드에는 **올라온 사진 모두**(최근 것부터 최대 30장)가 나온다(12/22, 전에는 상세 카드도 가장 최근 것만). 부적절한 사진은 팀이 DB에서 직접 지운다. 올리는 화면에 공개된다는 안내를 둔다.

## 담당과 폴더 (자기 폴더 밖은 수정 금지)

| 폴더 | 내용 | 담당 |
|---|---|---|
| `frontend/` | React + Vite 화면, Kakao Maps | 주소현, 김민선 |
| `backend/app/routers/`, `backend/app/services/` | FastAPI API, 추천 순위·코스 로직 | 주소현, 김민선 |
| `db/init/`, `pipeline/` | 스키마·SQL, 공공데이터 전처리·적재 | 김채연 |
| `backend/app/agent/`, `backend/app/auth/` | LLM 프롬프트·거절·토큰 제한, 로그인 | 김지호 |
| `docker-compose.yml`, `Dockerfile`, `.env.example` | 실행·배포, Docker 검증 | 김지호 |
| `docs/api.md`, `db/init/*.sql` | **공유 계약** — 아래 규칙 | 전원 합의 |

- **주소현·김민선은 페어로 일한다**: 김민선 컴퓨터 한 대, 한 브랜치에서 같이 화면을 보며 작업한다. 한 명이 AI에게 지시하고 다른 한 명은 결과를 확인하며, 기능 하나마다 역할을 바꾼다.
  - 두 사람은 비전공자다. AI는 이 폴더에서 작업할 때 한 번에 작은 단계로 진행하고, 무엇을 왜 바꿨는지 쉬운 한국어로 설명하며, 사용자가 화면에서 직접 확인할 방법을 알려준다.
- 작업 중 다른 사람 폴더를 고쳐야 하면 **고치지 말고** 무엇이 필요한지 사용자에게 알린다.
- 라이브러리 추가(`package.json`, `requirements.txt`)는 그 변경만 담은 PR로 따로 올린다.

## 공유 계약
- **API 명세는 `docs/api.md`가 정답이다.** 프론트와 백엔드는 이 문서대로만 구현한다. 바꿀 땐 문서부터 PR로 고치고 팀 확인 후 코드를 바꾼다.
- **DB 스키마·데이터는 Neon `dev`에서 먼저 확인하고, 같은 SQL·스크립트로 `production`에 반영한다**(김채연). 손으로만 고친 변경은 남기지 않는다.
- **DB 스키마는 `db/init/`의 번호 붙은 SQL 파일**(`001_init.sql`, `002_add_tags.sql` …)로만 바꾼다. 이미 머지된 파일은 수정하지 않고 새 번호 파일을 추가한다.
- 프론트는 API가 준비되기 전엔 `frontend/src/mocks/`의 목 JSON으로 개발한다.

## 기술 스택
- 프론트: React + Vite, Kakao Maps JS SDK. 카카오맵 키가 생기기 전까지는 임시로 Leaflet + OpenStreetMap을 쓴다.
- 찜·도감: **로그인한 사용자만, DB에 저장**한다. 비로그인 사용자는 추천·코스·지도까지 쓰고, 찜을 누르면 로그인을 안내한다. 테이블은 김채연이 `db/init/`에 만들고, 김지호(로그인)와 주소현·김민선(API)이 쓴다.
- 도감 카드·사진: 로그인한 사람은 **DB에 저장**한다(`card`, `card_photo`). 로그인 없이는 `frontend/src/mocks/`의 예시 데이터와 기기(브라우저) 저장으로 "미리 보기"만 한다. 저장 코드는 `frontend/src/lib/dex.js`에 모여 있다.
- 백엔드: Python FastAPI + psycopg (ORM 없이 SQL 직접 작성). 엔드포인트: `/nopo`, `/chat`, `/course`, `/auth/*`
- 로그인: **카카오 소셜 로그인(OAuth)만** 쓴다. 자체 비밀번호는 저장하지 않는다. 키는 `.env`(`KAKAO_*`)에만 둔다.
- DB: PostgreSQL 18. Neon **`dev` 브랜치 = 개발·실험용**(김민선 앱, 김채연 DBeaver), Neon **`production` 브랜치 = 배포용**(Render 앱만, Neon의 기본 브랜치). Docker 검증용 로컬 DB도 `postgres:18`로 버전을 맞춘다.
- 데이터: Python, pandas, pyproj (중부원점 TM → WGS84)
- LLM: **Claude API(Anthropic)로 확정**했고 이미 연결했다(`anthropic` 라이브러리). 키와 모델은 `LLM_API_KEY`, `LLM_MODEL` 환경변수로만 주고, `backend/app/agent/` 안에서만 호출한다.

## 실행 (개발: Docker 없이)
개발 컴퓨터(김민선)는 Docker 없이 실행한다. 로컬에 DB를 설치하지 않고 Neon `dev` 브랜치에 접속한다.
```bash
cp .env.example .env   # DATABASE_URL = Neon dev 브랜치 주소 (김지호에게 받기)

# 터미널 1 — API: http://localhost:8000/api/health
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --env-file ../.env

# 터미널 2 — 화면: http://localhost:5173 (/api 는 8000 으로 프록시)
cd frontend
npm install
npm run dev
```
- DB 접속은 `DATABASE_URL` 환경변수 하나로만 한다(개발=Neon dev, 배포=Neon production).
- 라이브러리를 설치하면 반드시 `backend/requirements.txt` 또는 `frontend/package.json`에 남긴다. 배포(Docker)는 이 파일만 보고 빌드하므로, 빠지면 내 컴퓨터에선 되고 배포에선 깨진다.
- 로컬 전용 설정(내 컴퓨터 경로 등)을 코드에 넣지 않는다.
- Docker가 없는 컴퓨터에서 AI는 `docker` 명령을 쓰지 않는다.

## Docker (김지호: PR 검증·배포)
- `docker compose up --build` = Render와 같은 이미지(`app`, :8000) + 연습용 로컬 DB(`db`, `db/init/*.sql` 자동 실행). `app` 하나가 API(`/api/*`)와 빌드된 React 화면을 같이 서빙한다.
- 김지호는 PR을 머지하기 전에 이 명령으로 빌드·실행을 확인하고, 머지 후 Render 빌드 로그가 `Live`인지 확인한다.
- 다른 팀원은 Docker가 없어도 된다.

## 배포 (앱: Render / DB: Neon) — 절차는 `docs/deploy.md`
- `main`에 머지되면 Render가 루트 `Dockerfile`로 자동 빌드·배포한다. 별도 배포 작업은 없다.
- 구성: Render Web Service(Docker, Free, Singapore) 1개 + Neon Postgres(Free, Singapore) 1개. 둘 다 기간 제한이 없어 발표 후에도 포트폴리오로 유지된다.
- Render 환경변수 `DATABASE_URL`에 Neon **production 브랜치의 pooled** 연결 문자열(`sslmode=require` 포함)을 넣는다. 키는 Render 대시보드 환경변수에만 넣는다.
- 무료 제약: Render는 15분, Neon은 5분 접속이 없으면 잠든다. 첫 요청에 약 1분 걸린다 → **발표·테스트 직전에 미리 접속해 깨운다.**
- 서버 파일 시스템은 재시작 시 사라진다. 저장이 필요한 건 전부 DB에 넣는다.
- 소셜 로그인 콜백 URL: `https://<서비스명>.onrender.com/api/auth/{naver|kakao|google}/callback`

## AI 기능 원칙 (통합 기획서 4장)
- AI가 하는 일: 상황 해석, 대화형 응답 또는 객관식 질문·보기 생성(질문은 첫 질문 포함 최대 4번, 보기 3개), 추천 이유·코스 설명, 범위 밖 거절, 도감에 올린 사진이 그 가게가 맞는지 확인(로그인 뒤 구현. 확실하지 않으면 발급을 보류한다).
- **규칙이 하는 일: 노포 판정, 검색, 순위, 거리, 경로, 경기 시간 계산, 도감 등급·해금·스페셜 달수 뽑기.** 이건 LLM에 맡기지 않는다.
- 추천 이유는 **DB에 있는 사실만** 쓴다. 없는 메뉴·연도·평점을 지어내지 않는다.
- 범위 밖 질문 → `그건 제가 잘 모르겠어유. 대전 노포 찾는 건 자신 있으니께 그거 물어봐 줘유.`. 지원 지역 밖(예: 세종, 청주) → 아직 대전만 지원한다고 안내.
- 화면의 업력은 "인허가 기준 ○○년"으로 표기한다.

## 보안
- `.env`는 절대 커밋하지 않는다(`.gitignore`). 키는 `.env.example`에 이름만 적는다.
- API 키·OAuth 시크릿을 코드에 하드코딩하지 않는다. 소셜 로그인 사용자 정보는 서비스에 필요한 최소한(제공사, 고유 ID, 닉네임)만 저장한다.
- SQL은 항상 파라미터 바인딩(`%s`)을 쓴다. 문자열로 SQL을 이어 붙이지 않는다.
- 설문·인터뷰 참여자는 실명 대신 ID(S01, I01)로만 기록한다.

## Git
- `main`에 직접 커밋하지 않는다. 브랜치: `이름/작업` (예: `chaeyeon/schema-v1`, `jiho/docker`)
- 커밋 메시지는 **한글 한 줄**, 무엇을 했는지 쓴다. 예: `노포 검색 API 추가`, `태그 테이블 스키마 추가`
- 작은 단위로 자주 커밋하고, 기능 하나 끝나면 PR → 1명 확인 → **Squash merge**.
- PR 올리기 전에 `main`을 받아와서(`git pull origin main`) 충돌을 먼저 해결한다.
- PR 올리기 전에 내 컴퓨터에서 실행해 확인한다(개발: Docker 없이 / 김지호: 머지 전 Docker로 재확인).

## 미정 (정해지면 이 파일을 고친다)
- 도감 사진: AI 확인 방법
- 달수 그림: 카드 앞면, 스페셜 달수, 달수 옷 (지금은 기존 그림을 임시로 씀)
