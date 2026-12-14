-- 007_review.sql — 노포 후기(별점) (담당: 김채연)
-- 다녀온 노포에 별점 1~5와 짧은 한 줄을 남긴다. 한 사람이 한 노포에 하나만 쓰고, 다시 쓰면 고친다.
-- 별점은 챗봇 추천에 쓴다: 내가 2점 이하 준 집은 다시 추천하지 않고, 4점 이상 준 집의 태그를 내 취향에 더한다.
-- 모두의 평균 별점(후기 2개 이상)은 '찜 수'와 함께 인기 점수로 쓴다.
-- 탈퇴하면 users 행과 함께 지워진다(ON DELETE CASCADE). hidden = 신고 받아 팀이 숨긴 후기.

CREATE TABLE IF NOT EXISTS review (
    user_id     INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    nopo_id     INT NOT NULL REFERENCES nopo (id) ON DELETE CASCADE,
    stars       SMALLINT NOT NULL CHECK (stars BETWEEN 1 AND 5),
    body        TEXT NOT NULL DEFAULT '' CHECK (char_length(body) <= 200),
    hidden      BOOLEAN NOT NULL DEFAULT false,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, nopo_id)
);
CREATE INDEX IF NOT EXISTS review_nopo_idx ON review (nopo_id) WHERE NOT hidden;
