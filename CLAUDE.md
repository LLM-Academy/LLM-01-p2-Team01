# CLAUDE.md — 오늘의 노포 팀 개발 규칙

이 파일은 팀원 4명의 AI(Claude 등)가 공통으로 읽는 규칙이다. 기획 상세는 `README.md`를 본다.

## 프로젝트 한 줄
상황 한 문장 → 대화형 또는 객관식(사용자 선택) → 대전 노포 3곳 추천(이유·도보 코스·도감). MVP 범위: **대전 전체(5개 구)**, 확정 노포 488곳.
MVP에 없는 기능(리뷰 커뮤니티, 대중교통 경로, AI 일러스트 등)은 요청받기 전에 만들지 않는다.

## 담당과 폴더 (자기 폴더 밖은 수정 금지)

| 폴더 | 내용 | 담당 |
|---|---|---|
| `frontend/` | React + Vite 화면, Kakao Maps | 주소현, 김민선 |
| `backend/app/routers/`, `backend/app/services/` | FastAPI API, 추천 순위·코스 로직 | 주소현, 김민선 |
| `db/init/`, `pipeline/` | 스키마·SQL, 공공데이터 전처리·적재 | 김채연 |
| `backend/app/agent/`, `backend/app/auth/` | LLM 프롬프트·거절·토큰 제한, 로그인 | 김지호 |
| `docker-compose.yml`, `Dockerfile`, `.env.example`, `render.yaml` | 실행·배포 | 김지호 |
| `docs/api.md`, `db/init/*.sql` | **공유 계약** — 아래 규칙 | 전원 합의 |

- **주소현·김민선은 페어로 일한다**: 한 컴퓨터, 한 브랜치에서 같이 화면을 보며 작업한다. 한 명이 AI에게 지시하고 다른 한 명은 결과를 확인하며, 기능 하나마다 역할을 바꾼다.
  - 두 사람은 비전공자다. AI는 이 폴더에서 작업할 때 한 번에 작은 단계로 진행하고, 무엇을 왜 바꿨는지 쉬운 한국어로 설명하며, 사용자가 화면에서 직접 확인할 방법을 알려준다.
- 작업 중 다른 사람 폴더를 고쳐야 하면 **고치지 말고** 무엇이 필요한지 사용자에게 알린다.
- 라이브러리 추가(`package.json`, `requirements.txt`)는 그 변경만 담은 PR로 따로 올린다.

## 공유 계약
- **API 명세는 `docs/api.md`가 정답이다.** 프론트와 백엔드는 이 문서대로만 구현한다. 바꿀 땐 문서부터 PR로 고치고 팀 확인 후 코드를 바꾼다.
- **DB 스키마는 `db/init/`의 번호 붙은 SQL 파일**(`001_init.sql`, `002_add_tags.sql` …)로만 바꾼다. 이미 머지된 파일은 수정하지 않고 새 번호 파일을 추가한다.
- 프론트는 API가 준비되기 전엔 `frontend/src/mocks/`의 목 JSON으로 개발한다.

## 기술 스택
- 프론트: React + Vite, Kakao Maps JS SDK.
- 찜·도감: **로그인한 사용자만, DB에 저장**한다. 비로그인 사용자는 추천·코스·지도까지 쓰고, 찜을 누르면 로그인을 안내한다. 테이블은 김채연이 `db/init/`에 만들고, 김지호(로그인)와 주소현·김민선(API)이 쓴다.
- 백엔드: Python FastAPI + psycopg (ORM 없이 SQL 직접 작성). 엔드포인트: `/nopo`, `/chat`, `/course`, `/auth/*`
- 로그인: **네이버·카카오·구글 소셜 로그인(OAuth)**. 자체 비밀번호는 저장하지 않는다. 각 제공사 키는 `.env`(`NAVER_*`, `KAKAO_*`, `GOOGLE_*`)에만 둔다.
- DB: PostgreSQL 18 (로컬은 Docker `postgres:18`, 배포는 Neon Postgres 18 — 버전을 맞춘다)
- 데이터: Python, pandas, pyproj (중부원점 TM → WGS84)
- LLM: 제공사 미정(CJ 회신 대기). `LLM_API_KEY`, `LLM_MODEL` 환경변수로만 바꿔 끼울 수 있게 `backend/app/agent/` 안에서만 호출한다.

## 실행
```bash
cp .env.example .env   # 키 채우기
docker compose up --build
```
- 컨테이너는 둘: `db`(postgres) · `app`(:8000). `app` 하나가 FastAPI API(`/api/*`)와 빌드된 React 화면을 같이 서빙한다(같은 주소라 CORS·로그인 쿠키 문제가 없다).
- 화면 개발 중엔 `frontend/`에서 `npm run dev`(Vite)로 띄우고 `/api`는 `localhost:8000`으로 프록시한다.
- 누구 컴퓨터에서든 위 두 줄로 똑같이 떠야 한다. 로컬 전용 설정을 코드에 넣지 않는다.
- DB 접속은 `DATABASE_URL` 환경변수 하나로만 한다(로컬=compose의 db, 배포=Neon).

## 배포 (앱: Render / DB: Neon) — 절차는 `docs/deploy.md`
- `main`에 머지되면 Render가 루트 `Dockerfile`로 자동 빌드·배포한다. 별도 배포 작업은 없다.
- 구성: Render Web Service(Docker, Free, Singapore) 1개 + Neon Postgres(Free, Singapore) 1개. 둘 다 기간 제한이 없어 발표 후에도 포트폴리오로 유지된다.
- Render 환경변수 `DATABASE_URL`에 Neon 연결 문자열(`sslmode=require` 포함)을 넣는다. 키는 Render 대시보드 환경변수에만 넣는다.
- 무료 제약: Render는 15분, Neon은 5분 접속이 없으면 잠든다. 첫 요청에 약 1분 걸린다 → **발표·테스트 직전에 미리 접속해 깨운다.**
- 서버 파일 시스템은 재시작 시 사라진다. 저장이 필요한 건 전부 DB에 넣는다.
- 소셜 로그인 콜백 URL: `https://<서비스명>.onrender.com/api/auth/{naver|kakao|google}/callback`

## AI 기능 원칙 (README 5·6장)
- AI가 하는 일: 상황 해석, 대화형 응답 또는 객관식 질문·보기 생성(질문 최대 3개, 보기 3개), 추천 이유·코스 설명, 범위 밖 거절.
- **규칙이 하는 일: 노포 판정, 검색, 순위, 거리, 경로.** 이건 LLM에 맡기지 않는다.
- 추천 이유는 **DB에 있는 사실만** 쓴다. 없는 메뉴·연도·평점을 지어내지 않는다.
- 범위 밖 질문 → `제가 답변할 수 없는 질문입니다`. 지원 지역 밖(예: 세종, 청주) → 아직 대전만 지원한다고 안내.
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
- 커밋 전에 `docker compose up`으로 내 변경이 뜨는지 확인한다.

## 미정 (정해지면 이 파일을 고친다)
- LLM 제공사
