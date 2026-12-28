-- 011_inquiry.sql — 문의 게시판 (담당: 김채연)
-- 마이페이지 → 고객센터 → 문의하기. 칸과 글자 수는 docs/api.md '문의 게시판'(PR 129 초안)과 같다.
-- 글 하나에 답글 하나. 답글은 팀이 reply 와 replied_at 을 같이 적는다(하나만 적으면 저장되지 않는다):
--   UPDATE inquiry SET reply = '답글', replied_at = now() WHERE id = 7;
-- secret = 비밀글(남에게는 서버가 가린다), hidden = 신고 받아 팀이 숨긴 글.
-- 개인정보가 적혀 있을 수 있어 탈퇴하면 후기와 달리 답글까지 같이 지워진다(ON DELETE CASCADE).
-- 하루 5개 제한은 표가 아니라 서버가 센다.

CREATE TABLE IF NOT EXISTS inquiry (
    id          SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('가게 정보', '사진·후기', '오류', '내 정보', '기타')),
    title       TEXT NOT NULL CHECK (btrim(title) <> '' AND char_length(title) <= 40),
    body        TEXT NOT NULL CHECK (btrim(body) <> '' AND char_length(body) <= 500),
    secret      BOOLEAN NOT NULL DEFAULT false,
    hidden      BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    reply       TEXT CHECK (btrim(reply) <> ''),
    replied_at  TIMESTAMPTZ,
    CHECK ((reply IS NULL) = (replied_at IS NULL))
);
CREATE INDEX IF NOT EXISTS inquiry_user_idx ON inquiry (user_id, created_at);
