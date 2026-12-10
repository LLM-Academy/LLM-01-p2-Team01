# 배포·Docker 가이드

## 구성
```
GitHub main 머지
   ↓ (자동)
Render Web Service ── Docker로 앱 실행 (React 화면 + FastAPI /api)
   ↓ DATABASE_URL
Neon Postgres 18 (Singapore)
```
- 앱: Render (무료, 기간 제한 없음, 15분 미접속 시 잠듦)
- DB: Neon (무료, 기간 제한 없음, 5분 미접속 시 잠듦 → 접속하면 자동으로 깨어남)
  - `production` 브랜치(Neon 기본 브랜치): 배포용. Render 앱만 연결
  - `dev` 브랜치: 개발·실험용. 김민선 개발 컴퓨터와 김채연 DBeaver가 연결

## Neon dev 브랜치 만들기 (김지호, 최초 1회)
1. Neon 콘솔 → 프로젝트 → **Branches** → **Create branch**
2. 이름 `dev`, Parent `production`, **Auto-delete `Never`**(기본값 "After 1 day"면 하루 뒤 삭제됨) → 생성
3. `dev` 브랜치의 **Connection string**(direct)을 복사해 김민선·김채연에게 **개인 메시지로** 전달
4. 망가지면 `dev`를 지우고 다시 만든다(production 은 영향 없음)

## 누가 무엇으로 실행하나

| 누가 | 도구 | DB |
|---|---|---|
| 김민선(+주소현) — 개발 | Docker 없이 `uvicorn` + `npm run dev` (CLAUDE.md "실행") | Neon `dev` |
| 김채연 — 데이터 | DBeaver + Python 스크립트 | Neon `dev` → 확인 후 `production` |
| 김지호 — 검증·배포 | Docker Desktop | 로컬 `db` 컨테이너 |
| Render — 배포 | `Dockerfile` (자동) | Neon `production` |

## Docker는 언제 쓰나 (김지호)

| 상황 | 명령 |
|---|---|
| PR 머지 전 검증 | PR 브랜치로 바꾼 뒤 `docker compose up --build` → `localhost:8000` |
| 끄기 | `Ctrl + C` 후 `docker compose down` |
| 로컬 DB를 처음부터 다시 (`db/init/*.sql` 바뀌었을 때) | `docker compose down -v` 후 `docker compose up --build` |
| 배포 | 안 씀. `main`에 머지하면 Render가 알아서 Docker로 빌드 |

- 로컬 `db` 컨테이너는 **연습용**이다. `down -v`로 지워도 Neon에는 영향이 없다.
- 검증에서 자주 나오는 실패: 개발 컴퓨터에서 설치한 라이브러리가 `requirements.txt`/`package.json`에 빠짐.

## Render 배포 (김지호, 최초 1회)
레포에 루트 `Dockerfile`이 생긴 뒤 진행한다.

1. render.com → **New → Web Service** → GitHub에서 `LLM-Academy/llm-01-p2-team01` 선택
   - 레포가 안 보이면 Render GitHub 앱에 `LLM-Academy` 조직 접근 허용이 필요하다(조직 관리자).
2. 설정
   | 항목 | 값 |
   |---|---|
   | Name | `nopo` (주소가 `https://nopo.onrender.com`처럼 됨) |
   | Region | **Singapore** |
   | Branch | `main` |
   | Runtime | **Docker** |
   | Instance Type | **Free** |
3. **Environment** 탭에 환경변수 입력 (값은 Render에만, 깃·단톡방 금지)
   | 키 | 값 |
   |---|---|
   | `DATABASE_URL` | Neon **production 브랜치의 pooled** 주소 (`-pooler` 들어간 것) |
   | `LLM_API_KEY`, `LLM_MODEL` | LLM 확정 후 |
   | `KAKAO_JS_KEY`, `KAKAO_REST_API_KEY` | 카카오 개발자 콘솔 |
   | `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 네이버 개발자센터 |
   | `KAKAO_CLIENT_ID`, `KAKAO_CLIENT_SECRET` | 카카오 로그인 |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google Cloud Console |
4. **Create Web Service** → 빌드 로그가 `Live`가 되면 주소로 접속해 확인
5. 각 로그인 제공사 콘솔에 콜백 URL 등록
   ```
   https://<서비스명>.onrender.com/api/auth/naver/callback
   https://<서비스명>.onrender.com/api/auth/kakao/callback
   https://<서비스명>.onrender.com/api/auth/google/callback
   ```
6. 이후엔 `main`에 머지할 때마다 자동 재배포된다.

## 잠들기 방지 (keep-alive)
- `.github/workflows/keep-alive.yml`이 한국 시간 09:00~23:59에 10분마다 `https://nopo.onrender.com/`을 호출해 Render를 깨워 둔다. 밤에는 잠든다.
- DB를 건드리지 않는 `/`만 호출한다. Render **Health Check Path도 `/`** 로 둔다(`/api/health`는 DB를 호출하므로 Neon이 계속 깨어 있어 무료 컴퓨트 시간을 쓴다).
- GitHub 예약 실행은 몇 분씩 늦을 수 있다. 실행 기록은 레포 **Actions** 탭에서 본다.

## 발표·시연 전 체크
- 시작 5분 전에 배포 주소를 한 번 열어 서버를 깨운다(밤·새벽이거나 예약 실행이 늦었을 때 대비, 첫 접속 약 1분).
- Render 대시보드 **Logs**에서 에러가 없는지 확인한다.

## Neon 주소 두 개
| 이름 | 쓰는 곳 |
|---|---|
| `DATABASE_URL` (direct) | DBeaver, 데이터 적재(`pipeline/`), `db/init/*.sql` 실행, 개발 컴퓨터 `.env` |
| `DATABASE_URL_POOLED` (`-pooler`) | Render 앱의 `DATABASE_URL` 환경변수 (**production** 브랜치 것) |

브랜치마다 주소가 다르다. `dev` 주소와 `production` 주소를 헷갈리지 않도록 이름을 붙여 보관한다.
