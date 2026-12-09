-- 001_init.sql — 테이블 초안 (담당: 김채연, 검토 후 머지)
-- 머지된 뒤에는 이 파일을 고치지 않고 002_*.sql 을 새로 추가한다.

-- 노포 (README 8장: 확정 488곳 + 검토 82곳)
CREATE TABLE nopo (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    category      TEXT NOT NULL,              -- 밥·국 / 고기 / 면 / 중식 / 해산물 / 주점 / 분식 / 제과
    district      TEXT NOT NULL,              -- 동구 / 중구 / 서구 / 유성구 / 대덕구 (대전 5개 구)
    address       TEXT NOT NULL,
    lat           DOUBLE PRECISION NOT NULL,  -- WGS84 (중부원점 TM 에서 변환)
    lng           DOUBLE PRECISION NOT NULL,
    license_date  DATE NOT NULL,              -- 인허가일자 (화면엔 "인허가 기준 ○○년")
    trust_score   SMALLINT NOT NULL CHECK (trust_score BETWEEN 0 AND 100),
    is_baekyeon   BOOLEAN NOT NULL DEFAULT FALSE,   -- 백년가게 여부
    status        TEXT NOT NULL DEFAULT 'confirmed'
                  CHECK (status IN ('confirmed', 'review', 'closed')),
    kakao_place_id TEXT,                      -- 카카오 로컬 매칭 결과
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX nopo_district_category_idx ON nopo (district, category);

-- 태그 (상황·분위기: 혼밥, 아침, 데이트 ...)
CREATE TABLE tag (
    id    SERIAL PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE
);

CREATE TABLE nopo_tag (
    nopo_id  INT NOT NULL REFERENCES nopo (id) ON DELETE CASCADE,
    tag_id   INT NOT NULL REFERENCES tag (id) ON DELETE CASCADE,
    PRIMARY KEY (nopo_id, tag_id)
);

-- 사용자 (네이버·카카오·구글 소셜 로그인, 비밀번호 저장 안 함)
CREATE TABLE users (
    id           SERIAL PRIMARY KEY,
    provider     TEXT NOT NULL CHECK (provider IN ('naver', 'kakao', 'google')),
    provider_id  TEXT NOT NULL,   -- 제공사가 주는 고유 ID
    nickname     TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, provider_id)
);

-- 찜
CREATE TABLE favorite (
    user_id     INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    nopo_id     INT NOT NULL REFERENCES nopo (id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, nopo_id)
);

-- 도감 카드 (등급은 저장하지 않고 업력·status 로 계산: 30~40 일반 / 40~50 희귀 / 50+ 전설 / closed 면 한정판)
CREATE TABLE card (
    user_id      INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    nopo_id      INT NOT NULL REFERENCES nopo (id) ON DELETE CASCADE,
    acquired_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, nopo_id)
);
