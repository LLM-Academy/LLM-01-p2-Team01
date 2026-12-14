-- 005_nopo_menu.sql — 노포 메뉴판 (메뉴 이름·가격). 상세 화면 "메뉴" 탭과 /api/nopo 의 menus 칸이 읽는다.
-- ※ Neon dev 에 이미 있는 nopo_menu 표의 구조를 그대로 옮겨 적은 것이다 (12/14, 김민선·주소현 PR).
--   표를 만든 김채연 확인이 필요하다. 데이터(메뉴 줄)는 이 파일에 없고 따로 넣어야 한다.
--   이미 표가 있는 DB(Neon dev)에서 다시 실행해도 아무것도 바뀌지 않는다.

CREATE TABLE IF NOT EXISTS nopo_menu (
    id          SERIAL PRIMARY KEY,
    nopo_id     INTEGER  NOT NULL REFERENCES nopo(id) ON DELETE CASCADE,
    sort_order  SMALLINT NOT NULL,                        -- 메뉴판에 보여 줄 순서 (1부터)
    name        TEXT     NOT NULL,                        -- 메뉴 이름 (예: 두부두루치기(소))
    price       INTEGER  CHECK (price >= 0),              -- 가격(원). 모르면 NULL
    is_main     BOOLEAN  NOT NULL DEFAULT FALSE,          -- 대표 메뉴 여부
    source      TEXT     NOT NULL DEFAULT '네이버플레이스',  -- 출처: 네이버플레이스, 네이버블로그, 착한가격업소
    checked_on  DATE     NOT NULL DEFAULT DATE '2026-12-11' -- 메뉴·가격을 확인한 날짜
);

CREATE INDEX IF NOT EXISTS nopo_menu_nopo_id_idx ON nopo_menu (nopo_id);
