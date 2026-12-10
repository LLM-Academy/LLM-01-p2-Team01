"""1차 최종(567)에서 빠졌지만 다시 넣을 곳을 모은다 → 대전_노포_추가.csv

Usage: python -I make_additions.py <20년이상_전체구.csv> <참고_노포최종에서_제외된곳.csv> <out.csv> [보류.csv]

1) 백년가게인데 상호·인허가일자 때문에 빠진 곳 (백년가게 목록 주소로 대조, 2026-12-08) → out.csv
2) 1차에서 '술집·카페 추정'으로 뺀 곳 → 보류.csv (2015년 대조 전이라 12/8에 보류 결정.
   2015 원본을 구하면 대조 후 다시 넣는다)
"""
import csv, sys

FINAL_COLS = ["등급", "업종", "구", "업소명", "인허가일자", "인허가경과(년)", "업태",
              "업종(2021 메뉴데이터)", "대표메뉴(2021)", "메뉴(2021)", "주소", "위도", "경도",
              "과거상호비교", "확인상태", "2015상호비교", "업종변경의심", "웹기록(2015이전)"]

# (업소명, 주소에 들어 있는 문자열) → 백년가게 목록의 이름
BAEKNYEON = {
    ("숯골원냉면 본점", "신성로84번길 18"): "숯골원냉면",
    ("사리원면옥", "중교로 62"): "주식회사 사리원푸드(사리원면옥 본점)",
    ("마당에모닥불하늘엔둥근달", "산내로 321-35"): "(주) 마당에모닥불하늘엔둥근달",
}


# 휴게음식점 인허가(15154921) 30년+ 61곳 중 확인을 거쳐 넣는 곳 (검수표_휴게음식점30년.csv, 2026-12-09)
# 20년이상_전체구.csv(일반음식점·제과점)에 없어서 값을 직접 적는다. 좌표는 2015 상가정보.
REST_CAFE = [{
    "등급": "A- 30년+ 전통상호", "업종": "휴게음식점", "구": "동구", "업소명": "인동왕만두",
    "인허가일자": "1989-03-28", "인허가경과(년)": "37", "업태": "일반조리판매",
    "주소": "대전광역시 동구 대전로 697 (인동)", "위도": "36.322422460772", "경도": "127.437171099504",
    "확인상태": "2015·2026 상가정보 같은 상호 (휴게음식점이라 2020~21 일반음식점 이력 없음)",
    "2015상호비교": "2015년에도 같은 상호(인동왕만두, 김밥/만두/분식)",
    "웹기록(2015이전)": "있음 (1978년 인동 개업 기사, bravo.etoday.co.kr/view/atc_view/1777)",
    "관리번호": "3640000-104-1989-00014",
    "추가사유": "휴게음식점 30년+ 검수로 추가 (검수표_휴게음식점30년.csv)",
}]


def main(all_path, excl_path, out_path, hold_path=None):
    out, hold = [], []
    for r in REST_CAFE:
        out.append({c: r.get(c, "") for c in FINAL_COLS + ["관리번호", "추가사유"]})
    for x in csv.DictReader(open(all_path, encoding="utf-8-sig")):
        for (name, addr), bname in BAEKNYEON.items():
            if x["업소명"] == name and addr in x["주소"]:
                y = {c: x.get(c, "") for c in FINAL_COLS}
                y["등급"] = "A 백년가게 인증"
                y["확인상태"] = "백년가게 인증"
                y["추가사유"] = f"백년가게 주소 대조로 추가 (목록명: {bname}, 원래 등급 {x['등급']})"
                out.append(y)
    for x in csv.DictReader(open(excl_path, encoding="utf-8-sig")):
        if "술집" in x["제외사유"]:
            y = {c: x.get(c, "") for c in FINAL_COLS}
            y["추가사유"] = f"보류: 술집 노포 후보, 2015 대조 필요 (1차 제외사유: {x['제외사유']})"
            hold.append(y)
    for path, data in ((out_path, out), (hold_path, hold)):
        if not path:
            continue
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FINAL_COLS + ["관리번호", "추가사유"])
            w.writeheader()
            w.writerows(data)
    print(len(out), "added,", len(hold), "on hold")


if __name__ == "__main__":
    main(*sys.argv[1:5])
