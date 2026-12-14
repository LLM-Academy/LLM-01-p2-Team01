# 프로토타입용 data.js 만들기: 정제 + 태그 + 보강 + 지역별칭 → window.NOPO, window.AREAS
# 실행: python prototype/make_data.py  (저장소 루트에서)
import csv, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rows(name):
    with open(os.path.join(ROOT, name), encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

ref = {r['노포ID']: r for r in rows('대전_노포_정제.csv')}
enr = {r['노포ID']: r for r in rows('대전_노포_보강.csv')}

def num(v):
    try: return int(float(v))
    except (TypeError, ValueError): return None

out = []
for t in rows('대전_노포_태그.csv'):
    i = t['노포ID']; r = ref.get(i, {}); e = enr.get(i, {})
    menus = [m.strip() for m in (r.get('메뉴(2021)') or '').split(',') if m.strip()]
    main = e.get('대표메뉴_관광공사') or r.get('대표메뉴(2021)') or t.get('메뉴키워드') or ''
    out.append({
        'id': i, 'n': t['업소명'], 'gu': t['구'], 'dong': t['동'], 'cat': t['음식분류'],
        'y': num(t['인허가연도']), 'age': num(t['업력(년)']),
        'lat': float(r['위도']) if r.get('위도') else None, 'lng': float(r['경도']) if r.get('경도') else None,
        'addr': r.get('주소', ''), 'kw': t.get('메뉴키워드', ''), 'main': main,
        'menu': menus[:6], 'info': e.get('메뉴정보', ''),
        'tags': t['태그'].split(), 'size': t.get('크기', ''),
        'w': {'sd': num(t['성심당도보(분)']), 'bp': num(t['야구장도보(분)']), 'st': num(t['대전역도보(분)'])},
        'open': t.get('여는시간', ''), 'close': t.get('닫는시간', ''), 'off': t.get('휴무', '') or e.get('쉬는날_관광공사', ''),
        'hsrc': t.get('영업시간출처', ''),
        'good': e.get('착한가격업소') == 'Y' or bool(e.get('착한가격메뉴')), 'price': e.get('착한가격메뉴', ''),
        'model': e.get('모범음식점') == 'Y', 'safe': e.get('식품안심업소') == 'Y',
        'park': e.get('주차', ''), 'bus': r.get('가까운정류장', ''), 'busw': num(r.get('도보(분)')),
        # 상세 카드용
        'her': t.get('가까운문화유산', ''), 'hraw': e.get('영업시간_관광공사') or t.get('영업시간원문', ''),
        'more': e.get('취급메뉴_관광공사', ''), 'mdate': e.get('모범음식점_지정일', ''), 'pack': e.get('포장', ''),
    })

areas = [{'a': a['별칭'], 'dongs': a['동목록'].split(), 'gu': a['구'], 'type': a['유형']} for a in rows('대전_지역별칭.csv') if a['동목록'].strip()]

with open(os.path.join(ROOT, 'prototype', 'data.js'), 'w', encoding='utf-8') as f:
    f.write('// make_data.py로 생성 · 노포 %d곳\n' % len(out))
    f.write('window.NOPO=' + json.dumps(out, ensure_ascii=False, separators=(',', ':')) + ';\n')
    f.write('window.AREAS=' + json.dumps(areas, ensure_ascii=False, separators=(',', ':')) + ';\n')
print(len(out), 'good', sum(o['good'] for o in out), 'model', sum(o['model'] for o in out), 'safe', sum(o['safe'] for o in out), 'nolat', sum(o['lat'] is None for o in out))

# 구 경계 (지도 탭)
with open(os.path.join(ROOT, '대전_구경계.geojson'), encoding='utf-8') as f:
    gu = json.load(f)
with open(os.path.join(ROOT, 'prototype', 'data.js'), 'a', encoding='utf-8') as f:
    f.write('window.GU=' + json.dumps(gu, ensure_ascii=False, separators=(',', ':')) + ';\n')
