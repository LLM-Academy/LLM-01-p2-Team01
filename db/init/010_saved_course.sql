-- 010_saved_course.sql — 저장한 코스 (담당: 김채연)
-- 코스를 다시 그릴 수 있는 최소한만 담는다: 노포, 들를 곳 이름(순서대로), 출발지.
-- 좌표·걷는 길·걷는 시간은 담지 않는다. 화면이 이름으로 spots.json·walks.json 에서 다시 찾는다.
--   spots: frontend/src/mocks/spots.json 의 n (팀이 만든 목록). 카카오 검색 결과는 정책상 이름·좌표를 저장할 수 없으니 넣지 않는다
--   start: lib/shared.js LMS 의 key (성심당·대전역·볼파크). 출발지가 없거나 그 밖의 장소면 ''
-- 탈퇴하면 같이 지워진다.

CREATE TABLE IF NOT EXISTS saved_course (
    id          SERIAL PRIMARY KEY,
    user_id     INT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    nopo_id     INT NOT NULL REFERENCES nopo (id) ON DELETE CASCADE,
    spots       TEXT[] NOT NULL CHECK (cardinality(spots) BETWEEN 1 AND 5 AND char_length(array_to_string(spots, '')) <= 200),
    start       TEXT NOT NULL DEFAULT '' CHECK (char_length(start) <= 30),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, nopo_id, spots, start)
);
