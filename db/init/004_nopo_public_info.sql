-- 004_nopo_public_info.sql — 공공데이터로 보강한 노포 정보 (담당: 김채연)
-- 값은 pipeline/data/대전_노포_보강.csv 에서 pipeline/load_nopo.py 가 넣는다.
-- 출처별로 있는 가게만 값이 있고, 나머지는 NULL / FALSE 다.

ALTER TABLE nopo
    -- 메뉴: 434곳 모두 값이 있다. 출처가 '업종' 이면 메뉴가 아니라 가게 종류(예: 백반/한정식, 중국집)다.
    --   → 추천 이유에서 "대표 메뉴 ○○" 가 아니라 "○○집" 으로 말한다.
    ADD COLUMN menu_info     TEXT,
    ADD COLUMN menu_source   TEXT CHECK (menu_source IN ('메뉴자료2021', '관광공사', '착한가격업소', '모범음식점', '업종')),
    ADD COLUMN biz_type      TEXT,     -- 소진공 상가정보 2026 업종 소분류

    -- 모범음식점 (행정안전부, 지정 유지·영업 중)
    ADD COLUMN is_model_restaurant BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN model_main_food     TEXT,

    -- 착한가격업소 (행정안전부, 2026.9.30 기준). 메뉴 가격은 이 값만 화면에 보여 준다 (2021 메뉴 자료 가격은 오래됨)
    ADD COLUMN is_good_price   BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN good_price_menu TEXT,   -- 예: '칼국수 8,000원 / 수육 25,000원'

    -- 식품안심업소 (구 위생등급, 식약처)
    ADD COLUMN is_food_safe    BOOLEAN NOT NULL DEFAULT FALSE,

    -- 한국관광공사 TourAPI (관광공사에 등록된 가게만)
    ADD COLUMN tour_content_id TEXT,
    ADD COLUMN parking         TEXT CHECK (parking IN ('가능', '불가')),  -- NULL = 모름
    ADD COLUMN open_hours      TEXT,
    ADD COLUMN closed_days     TEXT,
    ADD COLUMN tour_main_menu  TEXT,
    ADD COLUMN tour_menus      TEXT;
