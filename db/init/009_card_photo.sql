-- 009_card_photo.sql — 도감 카드 사진 저장소 (담당: 김채연)
-- 카드 한 장에 가게 사진(out)과 메뉴 사진(menu) 한 장씩. 종류 이름은 frontend/src/lib/dex.js 와 같다.
-- 화면에서 긴 쪽 720px JPEG 로 줄여 올린다. 한 장 500KB 까지.
-- 카드(card)를 먼저 넣고 사진을 넣는다. 카드를 지우거나 탈퇴하면 사진도 같이 지워진다.

CREATE TABLE IF NOT EXISTS card_photo (
    user_id     INT NOT NULL,
    nopo_id     INT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('out', 'menu')),
    image       BYTEA NOT NULL CHECK (octet_length(image) <= 500000),
    mime        TEXT NOT NULL CHECK (mime IN ('image/jpeg', 'image/png', 'image/webp')),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, nopo_id, kind),
    FOREIGN KEY (user_id, nopo_id) REFERENCES card (user_id, nopo_id) ON DELETE CASCADE
);
