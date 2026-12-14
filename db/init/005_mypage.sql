-- 005_mypage.sql — 마이페이지 저장소 (담당: 김채연)
-- 프로필 사진, 취향 설정, 추천받은 기록. 기존 표는 건드리지 않고 새 표만 추가한다.
-- 닉네임은 001의 users.nickname 을 그대로 쓴다.
-- 탈퇴하면 users 행을 지우고, 아래 표는 ON DELETE CASCADE 로 같이 지워진다.

-- 프로필 사진: 화면에서 256px JPEG 로 줄여 올린다. 한 사람 한 장, 300KB 까지
CREATE TABLE IF NOT EXISTS user_avatar (
    user_id     INT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    image       BYTEA NOT NULL CHECK (octet_length(image) <= 300000),
    mime        TEXT NOT NULL CHECK (mime IN ('image/jpeg', 'image/png', 'image/webp')),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 취향 설정: 좋아하는 태그, 조건이 다 안 맞을 때 먼저 볼 순서, 자주 가는 동네(랜드마크 태그)
CREATE TABLE IF NOT EXISTS user_pref (
    user_id     INT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    tags        TEXT[] NOT NULL DEFAULT '{}',
    priority    TEXT[] NOT NULL DEFAULT '{distance,price,likes}'
                CHECK (priority <@ ARRAY['distance', 'price', 'likes']::TEXT[]),
    areas       TEXT[] NOT NULL DEFAULT '{}',
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 추천받은 기록: 챗봇에 한 말과 추천받은 노포 (개인정보처리방침의 '챗봇 이용 기록', 보관 기간은 방침에서 정함)
CREATE TABLE IF NOT EXISTS rec_history (
    id          SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    asked       TEXT NOT NULL CHECK (char_length(asked) <= 300),
    nopo_ids    INT[] NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS rec_history_user_idx ON rec_history (user_id, created_at DESC);

-- 찜 수(하트 옆 숫자)는 favorite 를 세서 보여 준다
CREATE INDEX IF NOT EXISTS favorite_nopo_idx ON favorite (nopo_id);
