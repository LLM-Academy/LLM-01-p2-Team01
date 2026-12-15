"""확정 노포에 분위기·감성 해시태그를 붙인다 (공공데이터 규칙만, AI 없음).

입력
  대전_노포_정제.csv                       확정 노포 (refine_nopo.py → add_bus_stops.py 결과)
  원본데이터/인허가_API/*.json              시설총규모(㎡), 위생업태, 다중이용업소, 영업장주변
  원본데이터/구청_음식점현황/15097765_*.zip  운영시간 (2021 무렵, 네이버 출처)
  대전_동네감성.csv (있으면)                팀이 채운 동네 감성 문구
  원본데이터/전통시장, 원본데이터/국가유산      #시장통, #문화유산옆
  LANDMARKS(야구장·대전역·성심당 좌표)          #야구장가는길 #대전역도보 #성심당근처 + 도보(분) 컬럼 (페르소나 동선)
  MENU_KEYS                                   메뉴키워드 컬럼 + 메뉴 태그, #대전명물 (챗봇 메뉴 질문용)

출력
  대전_노포_태그.csv      노포별 태그
  대전_동네감성.csv       없을 때만 빈 표로 만든다 (동별 노포 수 + 빈 감성 칸)

태그 규칙은 README/대화에서 정한 것. 크기·업종으로 짐작하던 추정 태그(#혼밥하기좋은 등)와 #고향이름은 12/10 팀 결정으로 뺐다.
"""
import csv
import glob
import io
import json
import math
import os
import re
import zipfile
from collections import Counter, defaultdict

NOPO = '대전_노포_정제.csv'
LIC_GLOB = '원본데이터/인허가_API/*.json'
TEXT_ZIP = '원본데이터/구청_음식점현황/15097765_관내음식점텍스트데이터셋.zip'
DONG = '대전_동네감성.csv'
MARKET = '원본데이터/전통시장/전국전통시장표준데이터.csv'   # 공공데이터포털 15012894
MARKET_M = 150   # 시장 좌표에서 이 거리 안이면 #시장통
OUT = '대전_노포_태그.csv'

HERITAGE = '원본데이터/국가유산/대전_국가유산목록.csv'   # 국가유산청 OpenAPI
HERITAGE_M = 300  # 국가유산에서 이 거리 안이면 #문화유산옆
# 가 볼 수 있는 유산만 (그림·책 같은 동산 유산, 무형유산 제외)
HERITAGE_KEEP = {'국가등록문화유산', '사적', '천연기념물', '국가민속문화유산', '시도기념물', '시도민속문화유산'}
HERITAGE_PLACE = r'가옥|고택|사$|사택|정$|정려|당$|재$|각$|묘$|비$|탑|교$|터$|청사|강당|은행|지점|교사|망루|본관|관사|건물|성$|산성|서원|향교|루$|원$|유적'

# 페르소나(야구팬·본가 방문객) 동선 기준점. 좌표는 소진공 상가정보 2026의 같은 주소 점포 좌표.
LANDMARKS = {
    # 이름: (위도, 경도, 태그, 도보 기준(분))
    '야구장': (36.31734, 127.42801, '#야구장가는길', 15),   # 대전한화생명볼파크, 중구 대종로 373
    '대전역': (36.33442, 127.43210, '#대전역도보', 10),     # 동구 중앙로 215
    '성심당': (36.32775, 127.42724, '#성심당근처', 10),     # 성심당 본점, 중구 대종로480번길 15
}

# 챗봇 '메뉴' 질문용 대표 메뉴 키워드 (앞에 있을수록 우선). 메뉴(2021) → 대표메뉴 → 상호 순으로 찾는다.
MENU_KEYS = [
    ('두부두루치기', r'두부두루치기|두부\+오징어'), ('두루치기', r'두루치기'),
    ('칼국수', r'칼국수|손국수|수제비'), ('냉면', r'냉면|면옥|막국수|밀면'), ('국수', r'국수(?!.*칼)'),
    ('짜장·짬뽕', r'짜장|짬뽕|반점|중화|탕수육'), ('국밥', r'국밥|순대국|따로국밥'), ('해장국', r'해장국|선지|콩나물국|올갱이'),
    ('설렁탕·곰탕', r'설렁|곰탕|소머리|도가니'), ('백숙·삼계탕', r'백숙|삼계탕|삼게탕|토종닭'), ('추어탕', r'추어'),
    ('보신탕', r'보신|영양탕|사철탕'), ('감자탕', r'감자탕|뼈해장'), ('순대', r'순대'),
    ('닭갈비·닭볶음', r'닭갈비|닭볶음|닭도리'), ('낙지·쭈꾸미', r'낙지|쭈꾸미|주꾸미'),
    ('삼겹살', r'삼겹|돼지구이|생고기'), ('갈비', r'갈비'), ('소고기', r'한우|등심|불고기|육회'),
    ('곱창·막창', r'곱창|막창|대창'), ('족발·보쌈', r'족발|보쌈|수육'), ('오리', r'오리'),
    ('회', r'회(?!관)|횟집|물회|초밥'), ('복어', r'복국|복어|복집'), ('아귀·해물찜', r'아구|아귀|해물찜|해물탕|동태|생태|매운탕'),
    ('생선구이', r'생선|고등어|조기|갈치'), ('찌개·백반', r'백반|정식|한정식|찌개|청국장|된장|보리밥|김치전골'), ('비빔밥', r'비빔'),
    ('만두', r'만두|찐빵'), ('분식', r'떡볶이|김밥|분식|라면'), ('빵·과자', r'빵|제과|베이커리|과자'), ('돈가스·경양식', r'돈가스|돈까스|경양식|함박'),
    ('전·막걸리', r'부침|빈대떡|파전|막걸리|전집'), ('치킨·통닭', r'통닭|치킨'),
]
DAEJEON_SPECIAL = {'두부두루치기', '두루치기', '칼국수'}   # 대전 대표 음식으로 소개되는 것

SMALL_M2 = 26   # 약 8평 이하 (중구·동구 30년+ 하위 25%)
LARGE_M2 = 88   # 약 27평 이상 (상위 25%). 주방 포함 면적이라 좌석 크기와 다를 수 있음

SOUP = r'칼국수|국밥|탕(?!수)|찌개|설렁|곰탕|순대국|해장|국수|수제비|우동|짬뽕|전골|두루치기'
HANGOVER = r'해장|국밥|선지|콩나물|올갱이|복국|북어'
COLD = r'냉면|콩국수|밀면|막국수|물회|면옥'
NORTH = r'함경|함흥|평양|이북|황해|개성|진남포|신의주|사리원|원산'


def norm(s):
    return re.sub(r'\s|\(.*?\)', '', s or '')


def dist_m(lat1, lon1, lat2, lon2):
    return math.hypot((lat1 - lat2) * 111000, (lon1 - lon2) * 89000)


def load_license():
    lic = {}
    for f in glob.glob(LIC_GLOB):
        if 'hist' in os.path.basename(f):
            continue
        for r in json.load(open(f, encoding='utf-8')):
            lic[r['MNG_NO']] = r
    return lic


def load_hours():
    z = zipfile.ZipFile(TEXT_ZIP)
    rows = csv.DictReader(io.StringIO(z.read('관내 음식점 텍스트 데이터셋.csv').decode('cp949')))
    by = defaultdict(list)
    for r in rows:
        if r['운영시간정보'].strip():
            by[norm(r['음식점명'])].append(r)
    return by


def parse_hours(text):
    """첫 번째 'HH:MM~HH:MM'만 읽는다. 24:00, 자정 넘김은 늦게까지로 본다."""
    m = re.search(r'(\d{1,2}):(\d{2})\s*[~\-]\s*(\d{1,2}):(\d{2})', text)
    if not m:
        return None, None, False
    op, cl = int(m.group(1)), int(m.group(3))
    overnight = cl < op or cl >= 24
    return f'{op:02d}:{m.group(2)}', f'{cl:02d}:{m.group(4)}', overnight


def closed_days(text):
    parts = re.split(r'\|', text)
    found = [p.strip() for p in parts if '휴무' in p or '휴일' in p]
    if '연중무휴' in text:
        return '연중무휴'
    days = re.findall(r'[월화수목금토일]요일|공휴일|명절|첫째주|둘째주|셋째주|넷째주|마지막주', ' '.join(found))
    return ' '.join(dict.fromkeys(days))


def dong_of(addr):
    m = re.search(r'\(([가-힣0-9]+동)[,)]', addr)
    return m.group(1) if m else ''


def load_markets():
    if not os.path.exists(MARKET):
        return []
    out = []
    for m in csv.DictReader(open(MARKET, encoding='utf-8-sig')):
        if m['소재지도로명주소'].startswith('대전') or m['소재지지번주소'].startswith('대전'):
            try:
                out.append((m['시장명'], float(m['위도']), float(m['경도'])))
            except ValueError:
                pass
    return out


def load_heritage():
    if not os.path.exists(HERITAGE):
        return []
    out = []
    for h in csv.DictReader(open(HERITAGE, encoding='utf-8-sig')):
        try:
            lat, lon = float(h['위도']), float(h['경도'])
        except ValueError:
            continue
        if lat and lon and '무형' not in h['종목'] and (
                h['종목'] in HERITAGE_KEEP or re.search(HERITAGE_PLACE, h['명칭'])):
            out.append((h['명칭'], lat, lon))
    return out


def walk_min(m):
    return round(m * 1.3 / 80)   # 직선거리 × 1.3(실제 길) ÷ 80m/분, add_bus_stops.py와 같은 식


# 메뉴 키워드 직접 수정 (태그 목록에 없는 음식). 태그는 붙이지 않는다
MENU_KEY_FIX = {
    '3640000-101-1991-00095': '숨두부',   # 평양숨두부식당
}
GENERIC_WORDS = {'백반', '정식', '한정식', '수육', '비빔', '찌개'}


def pick_key(text, skip_generic=False):
    """메뉴를 쉼표·+ 로 나눠 앞 메뉴부터 보고, 한 메뉴 이름 안에서는 가장 뒤에 나오는 음식을 고른다.
    우리말 음식 이름은 끝 단어가 음식 종류라서 (회냉면 → 냉면, 소머리국밥 → 국밥, 박속낙지탕+칼국수 → 낙지).
    돌려주는 값: (키, 맞은 글자들, 그 메뉴 조각)"""
    for item in re.split(r"[,+/]", text):
        hits = [(m.end(), -i, key, m.group(0)) for i, (key, pat) in enumerate(MENU_KEYS)
                for m in re.finditer(pat, item)]
        # 백반·정식·수육·찌개·비빔은 일반 단어라, 같은 메뉴에 다른 음식이 있으면 그쪽을 고른다 (낙지볶음백반 → 낙지)
        specific = [h for h in hits if h[3] not in GENERIC_WORDS]
        if specific or skip_generic:
            hits = specific
        if hits:
            return max(hits)[2], {h[3] for h in hits}, item
    return '', set(), ''


def menu_key(menu, rep, name):
    """상호에 음식이 있으면 그게 대표 메뉴다 (숯골원냉면 → 냉면, 다복집 → 복어).
    다만 대표 메뉴 첫 줄에 그 음식이 들어 있으면 대표 메뉴를 따른다 (순대 → 순대국밥 → 국밥)."""
    nkey, nwords, _ = pick_key(name, skip_generic=True)
    rkey, _, ritem = pick_key(rep)
    if not rkey:
        rkey, _, ritem = pick_key(menu)
    if nkey and not any(w in ritem for w in nwords):
        return nkey
    return rkey or nkey


def main():
    lic = load_license()
    markets = load_markets()
    heritage = load_heritage()
    hours = load_hours()
    rows = [r for r in csv.DictReader(open(NOPO, encoding='utf-8-sig')) if r['정제결과'] == '확정']

    dong_feel = {}
    if os.path.exists(DONG):
        for d in csv.DictReader(open(DONG, encoding='utf-8-sig')):
            if d.get('동네감성', '').strip():
                dong_feel[(d['구'], d['동'])] = d['동네감성'].strip()

    out = []
    for r in rows:
        L = lic.get(r['관리번호'], {})
        name, addr = r['업소명'], r['주소']
        road = L.get('ROAD_NM_ADDR') or addr
        menu = r['메뉴(2021)'] + ',' + r['대표메뉴(2021)']
        food_text = menu + ',' + name          # 메뉴가 없으면 상호로 보충
        cat = r['음식분류']
        yrs = float(r['인허가경과(년)'] or 0)
        year = int(r['인허가일자'][:4]) if r['인허가일자'][:4].isdigit() else None
        try:
            m2 = float(L.get('FCLT_TOTAL_SCL') or 0)
        except ValueError:
            m2 = 0
        sanitary = L.get('SNTTN_BZSTAT_NM', '')
        n_menu = len([x for x in r['메뉴(2021)'].split(',') if x.strip()])

        tags = []

        # 시대·업력
        if year and yrs >= 30:                  # 백년가게 중 인허가가 최근인 곳은 연대 태그 없음
            tags.append(f'#{str(year)[2]}0년대부터')
        if yrs >= 50:
            tags.append('#50년넘은전설')
        elif yrs >= 40:
            tags.append('#40년넘은')
        if r['등급'].startswith('A '):
            tags.append('#백년가게')

        # 크기
        size = ''
        if m2:
            size = '작음' if m2 <= SMALL_M2 else '넓음' if m2 >= LARGE_M2 else '보통'
        if size == '작음':
            tags.append('#작은가게')
        if size == '넓음':
            tags.append('#넓은가게')

        # 위치 감성
        if '번길' in road:
            tags.append('#골목안')
        if '지하' in road:
            tags.append('#지하노포')
        floors = re.search(r'[,\s]([\d,~\s]+)층', road)   # "1,2,3층", "2층" 등
        if floors and '지하' not in road:
            nums = [int(n) for n in re.findall(r'\d+', floors.group(1))]
            if nums and min(nums) >= 2:               # 1층이 없으면 위층에 숨은 가게
                tags.append('#2층숨은집')
        market = ''
        try:
            lat, lon = float(r['위도']), float(r['경도'])
            near = min(((dist_m(lat, lon, a, b), n) for n, a, b in markets), default=None)
            if near and near[0] <= MARKET_M:
                market = near[1]
        except ValueError:
            pass
        if market or '시장' in road + name:
            tags.append('#시장통')

        # 동선 (페르소나: 야구팬 경기 전후 · 본가 방문객 기차 · 성심당 쏠림 분산)
        walks = {}
        heri = ''
        try:
            lat, lon = float(r['위도']), float(r['경도'])
            for k, (a, b, tag, lim) in LANDMARKS.items():
                walks[k] = walk_min(dist_m(lat, lon, a, b))
                if walks[k] <= lim:
                    tags.append(tag)
            near = min(((dist_m(lat, lon, a, b), n) for n, a, b in heritage), default=None)
            if near and near[0] <= HERITAGE_M:
                heri = near[1]
                tags.append('#문화유산옆')
        except ValueError:
            pass

        # 메뉴 키워드 (챗봇 메뉴 질문용)
        mkey = menu_key(r['메뉴(2021)'], r['대표메뉴(2021)'], name)
        mkey_text = MENU_KEY_FIX.get(r['노포ID'], mkey)   # 태그는 만들지 않고 메뉴 키워드 글자만 바로잡는다
        if r['노포ID'] in MENU_KEY_FIX:
            mkey = ''
        if mkey:
            # 메뉴키워드는 '두부두루치기'로 남기고, 태그는 '#두루치기' 하나로 합친다
            tags.append('#' + ('두루치기' if mkey == '두부두루치기' else mkey).replace('·', ''))
        if mkey in DAEJEON_SPECIAL:
            tags.append('#대전명물')

        # 메뉴·날씨
        # 냉면집·돈가스집은 메뉴판에 '육수·우동'이 있어도 뜨끈한 국물집이 아니다 (챗봇 시험에서 냉면이 추천됨)
        if re.search(SOUP, food_text) and not re.search(COLD, (mkey or '') + name) and mkey != '돈가스·경양식':
            tags.append('#뜨끈한국물')
        if re.search(HANGOVER, food_text):
            tags.append('#해장')
        if re.search(COLD, food_text):
            tags.append('#시원한')
        if 0 < n_menu <= 3 and yrs >= 35:
            tags.append('#한우물')
        if cat == '주점' or sanitary in ('정종/대포집/소주방', '호프/통닭'):
            tags.append('#술한잔')

        # 이름 이야기
        if re.search(NORTH, name):
            tags.append('#이북식')

        # 영업시간 (이름 같고 150m 안)
        h_raw = op = cl = closed = ''
        for t in hours.get(norm(name), []):
            try:
                d = dist_m(float(r['위도']), float(r['경도']), float(t['위도']), float(t['경도']))
            except ValueError:
                continue
            if d < 150:
                h_raw = t['운영시간정보'].strip()
                op, cl, overnight = parse_hours(h_raw)
                closed = closed_days(h_raw)
                # 영업시간 태그(#새벽부터 등)는 12/10 팀 결정으로 뺐다. 시간 정보 칸은 남긴다.
                break

        dong = dong_of(addr)
        out.append({
            '노포ID': r['노포ID'],
            '구': r['구'],
            '동': dong,
            '업소명': name,
            '음식분류': cat,
            '인허가연도': year or '',
            '업력(년)': r['인허가경과(년)'],
            '면적(㎡)': m2 or '',
            '크기': size,
            '가까운시장': market,
            '메뉴키워드': mkey_text,
            '야구장도보(분)': walks.get('야구장', ''),
            '대전역도보(분)': walks.get('대전역', ''),
            '성심당도보(분)': walks.get('성심당', ''),
            '가까운문화유산': heri,
            '태그': ' '.join(tags),
            'AI감성': '',          # 팀이 감성 단어 목록을 정한 뒤 AI 초안 → 사람 확인
            '동네감성': dong_feel.get((r['구'], dong), ''),
            '여는시간': op or '',
            '닫는시간': cl or '',
            '휴무': closed,
            '영업시간원문': h_raw,
            '영업시간출처': '관내음식점텍스트(2021 무렵, 방문 전 확인)' if h_raw else '',
        })

    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    if not os.path.exists(DONG):
        cnt = Counter((o['구'], o['동']) for o in out if o['동'])
        with open(DONG, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['구', '동', '확정노포수', '동네감성'])
            for (gu, dong), n in sorted(cnt.items(), key=lambda x: (x[0][0], -x[1])):
                w.writerow([gu, dong, n, ''])

    # 요약
    print(f'{OUT}: {len(out)}곳')
    tc = Counter(t for o in out for t in o['태그'].split())
    for t, c in tc.most_common():
        print(f'  {t}\t{c}')
    print('  영업시간 있음', sum(1 for o in out if o['영업시간원문']))
    print('  동 미추출', sum(1 for o in out if not o['동']))


if __name__ == '__main__':
    main()
