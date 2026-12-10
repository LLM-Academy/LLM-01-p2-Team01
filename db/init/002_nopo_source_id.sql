-- 002_nopo_source_id.sql — 노포 고정 키 추가 (담당: 김채연)
-- source_id = 인허가 관리번호 (pipeline/data/대전_노포_정제.csv 의 노포ID).
-- 적재 스크립트(pipeline/load_nopo.py)가 이 값으로 같은 노포를 찾아 갱신한다.
-- 그래서 다시 적재해도 nopo.id 가 바뀌지 않고, 찜·도감(favorite, card)이 지워지지 않는다.

ALTER TABLE nopo ADD COLUMN source_id TEXT UNIQUE;
