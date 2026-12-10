-- 003_nopo_detail.sql — 추천·코스에 쓰는 노포 정보 추가 (담당: 김채연)
-- 값은 pipeline/data/대전_노포_태그.csv 에서 pipeline/load_nopo.py 가 넣는다.

ALTER TABLE nopo
    ADD COLUMN dong           TEXT,       -- 행정동 (예: 대흥동). "으능정이 근처" 같은 지역 별칭 검색용
    ADD COLUMN menu_keyword   TEXT,       -- 대표 메뉴 키워드 (예: 칼국수, 짜장·짬뽕). 2021 메뉴 자료 기반, 없는 가게는 NULL
    ADD COLUMN walk_min_sungsimdang     SMALLINT,  -- 성심당 본점까지 도보(분), 직선거리 기반 추정
    ADD COLUMN walk_min_daejeon_station SMALLINT,  -- 대전역까지 도보(분)
    ADD COLUMN walk_min_ballpark        SMALLINT;  -- 한화생명 볼파크까지 도보(분)
