-- 008_nopo_hours.sql — 네이버 플레이스 영업시간 (담당: 김채연)
-- 12/14 배포 DB에 손으로 먼저 만든 표를 파일로 남긴다(이미 있으면 그대로). 적재: pipeline 대전_노포_영업시간.csv 250곳.
-- 화면에 보이는 nopo.open_hours(관광공사)와 따로 둔다. 챗봇 날짜 추천(그날·그 시간 문 닫은 집 빼기)에만 쓰고 API로 내보내지 않는다.
-- 출처 약관 검토: COMPLIANCE.md 12/14 (네이버 지역정보 별도 DB화 제한 🔴, 사용자 결정으로 사용)

CREATE TABLE IF NOT EXISTS nopo_hours (
    nopo_id     INT PRIMARY KEY REFERENCES nopo (id) ON DELETE CASCADE,
    hours       TEXT NOT NULL,   -- "월~토 11:30~21:00 / 일 정기휴무 (매주 일요일) / 브레이크 15:00~17:00"
    source      TEXT NOT NULL,   -- 네이버플레이스
    checked_on  DATE NOT NULL
);
