// 노포지도: 구·업종 필터로 노포 찾기 (기획서 MVP 지도 필터). 1차 시연 프로토타입과 같다.
// AI 없이 /api/nopo 만 쓴다. 지도는 카카오맵(12/8 회의 결정). 카카오 키·도메인이 안 맞으면 예전 Leaflet + OpenStreetMap(흐린 회색)으로.
import { useEffect, useRef, useState } from 'react'
import CatIcon from '../components/CatIcon.jsx'
import Ico from '../components/Ico.jsx'
import NopoCard from '../components/NopoCard.jsx'
import { CourseSwipe } from '../components/Course.jsx'
import { repThumb } from '../lib/dex.js'
import mock from '../mocks/book.json'
import { ATTR, TILE, buildCourses, distFrom, fmtDist, useNopo } from '../lib/shared.js'
import { loadKakao, rings } from '../lib/kakao.js'
import { api, useMe } from '../lib/me.js'

// 찜한 곳: 로그인 전에는 예시 목록(mocks/book.json), 로그인하면 내 찜(/api/favorites)
const FAV_IDS = new Set(mock.favorites)
const NO_FAVS = new Set()
const GUS = ['전체', '동구', '중구', '서구', '유성구', '대덕구']
const CATS = ['전체', '밥·국', '고기', '면', '해산물', '중식', '주점', '분식', '제과']
// 노포 점: 지도를 키울수록 점도 커진다. 고른 집은 더 크고 가장 진한 주황에 흰 테두리. 카카오는 level 이 작을수록 가깝다
const dotRadius = (zoom) => (zoom >= 15 ? 11 : zoom >= 13 ? 9 : 7)
const kakaoRadius = (level) => (level <= 3 ? 10 : level <= 5 ? 8 : 6)
// 멀리서 보면(level 6 이상) 가까운 점끼리 숫자 묶음으로. 누르면 그 자리로 확대된다.
// 색은 한 계열(주황, 간판 등불 노랑과 고추 빨강 사이. 카카오 지도의 파란 물·초록 공원에 묻히지 않게): 낱개 점이 가장 연하고, 묶음은 수가 많을수록(10곳·40곳 넘으면) 진하게
const CLUSTER = (size, bg) => ({
  width: `${size}px`, height: `${size}px`, lineHeight: `${size - 4}px`, borderRadius: '50%', textAlign: 'center',
  background: bg, border: '2px solid #fff', color: '#fff', fontWeight: '700', fontSize: '12px',
  boxShadow: '0 1px 4px rgba(0,0,0,.3)',
})
const DOT = { color: '#fff', weight: 2, fillColor: '#F2A03D', fillOpacity: 0.95 }
const DOT_ON = { color: '#fff', weight: 3, fillColor: '#B04A10', fillOpacity: 1 }

// 목록 정렬. 같으면 오래된 집이 먼저. 찜·별점이 없는 집은 뒤로 간다
const SORTS = {
  fit: ['검색에 맞는 순', () => 0], // 검색했을 때만 고를 수 있다. 순서는 searchNopo 가 정한다
  old: ['오래된 순', () => 0],
  new: ['최신순', (a, b) => b.license_year - a.license_year],
  likes: ['좋아요 많은 순', (a, b, s) => (s[b.id]?.likes || 0) - (s[a.id]?.likes || 0)],
  stars: ['별점 높은 순', (a, b, s) => (s[b.id]?.avg || 0) - (s[a.id]?.avg || 0) || (s[b.id]?.reviews || 0) - (s[a.id]?.reviews || 0)],
}

// 노포 찾기: 가게 이름과 메뉴 이름(대표 메뉴·메뉴판)으로만 찾는다. "진로집 두루치기"처럼 띄어 쓴 말은 모두 들어 있어야 한다.
// 순서: 가게 이름이 맞는 집 → 대표 메뉴가 맞는 집 → 메뉴판에 있는 집. dish 는 맞은 메뉴 이름(결과 줄에 보여 준다)
const squash = (s) => (s || '').replace(/\s/g, '').toLowerCase()
function searchNopo(list, q) {
  const words = q.trim().split(/\s+/).map(squash).filter(Boolean)
  if (!words.length) return []
  const whole = squash(q)
  return list
    .map((n) => {
      const dishes = [n.menu, ...n.menus.map((m) => m.name)].filter(Boolean)
      const text = [n.name, ...dishes].map(squash).join(' ')
      if (!text.includes(whole) && !words.every((w) => text.includes(w))) return null
      const dish = dishes.find((d) => squash(d).includes(whole)) || dishes.find((d) => words.some((w) => squash(d).includes(w)))
      return { n, dish, rank: squash(n.name).includes(whole) ? 0 : dish && dish === n.menu ? 1 : 2 }
    })
    .filter(Boolean)
    .sort((a, b) => a.rank - b.rank || a.n.license_year - b.n.license_year)
}

let guPromise = null
const loadGu = () => (guPromise ||= fetch('/data/gu.json').then((r) => r.json()).catch(() => null))

export default function MapPage({ needLogin, openDetail }) {
  const { list, error } = useNopo()
  const [gu, setGu] = useState('전체')
  const [cat, setCat] = useState('전체')
  const [favOnly, setFavOnly] = useState(false) // "♥ 찜한 곳"을 눌렀는지. 켜면 지도와 아래 목록이 찜한 곳만 남는다
  const { me, toast } = useMe()
  const [myFavs, setMyFavs] = useState(null) // 로그인한 사람의 찜 (노포 id)
  const favs = me ? myFavs || NO_FAVS : FAV_IDS
  const [q, setQ] = useState(null) // 검색창에 쓴 말. null 이면 검색창이 접혀 있다
  const [drop, setDrop] = useState(false) // 검색 결과 목록이 펼쳐져 있는지
  const [found, setFound] = useState(null) // "모두 보기"로 지도·목록에 남긴 검색 결과 { q, ids }
  const hits = q ? searchNopo(list || [], q) : []
  const onlyIds = found ? found.ids : favOnly ? favs : null // 지도는 이 값이 바뀔 때만 다시 그린다
  const [sort, setSort] = useState('old')
  const [scores, setScores] = useState({}) // 노포 id → { likes, avg, reviews }
  const [limit, setLimit] = useState(30) // 목록에 몇 곳까지 보여 줄지
  const [picked, setPicked] = useState(null)
  const [course, setCourse] = useState(null)
  const [noMap, setNoMap] = useState(false)
  const mapEl = useRef(null)
  const mapRef = useRef(null)
  const headRef = useRef(null) // 검색·찜·지역 줄과 업종 그림 메뉴 (목록을 내려도 화면 위에 붙어 있다)
  const catRef = useRef(null) // 업종 그림 메뉴 (한 줄, 옆으로 넘긴다)
  const listRef = useRef(null)
  const topRef = useRef(null) // 지도 바로 위 자리 표시 (지도가 원래 어디 있는지 재는 데 쓴다)
  const sheetRef = useRef(null) // 아래에서 올라오는 카드 창
  const courseRef = useRef(null)
  const [room, setRoom] = useState({ view: 0, map: 0 }) // 화면(스크롤 칸)과 지도의 높이. 카드 창의 자리와 최대 높이를 정한다
  const dots = useRef(new Map()) // 노포 id → 점 칠하기 함수 (on, 반지름)
  const pickedId = useRef(null)

  useEffect(() => {
    if (me && favOnly) api('/favorites').then((r) => setMyFavs(new Set(r.map((n) => n.id)))).catch(() => setMyFavs(new Set()))
  }, [me?.id, favOnly])
  // 고른 업종이 가운데로 오게 옆으로 넘긴다 (다른 필터가 '전체'로 되돌릴 때도)
  useEffect(() => {
    const row = catRef.current
    const on = row?.querySelector('.on')
    if (on) row.scrollTo({ left: on.offsetLeft - row.offsetLeft - (row.clientWidth - on.offsetWidth) / 2, behavior: 'smooth' })
  }, [cat])
  useEffect(() => setLimit(30), [gu, cat, favOnly, sort, found])

  async function changeSort(next) {
    if (next === 'likes' || next === 'stars') {
      try {
        const s = await api('/scores') // 고를 때마다 새로 받는다 (방금 누른 하트도 반영)
        setScores(s)
        if (next === 'stars' && !Object.values(s).some((x) => x.avg)) toast('아직 별점이 없어서 오래된 순으로 보여 드려유')
      } catch {
        return toast('순서를 못 바꿨어유. 조금 있다 다시 해 봐유')
      }
    }
    setSort(next)
  }

  const shown = (list || [])
    .filter((n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat) && (!onlyIds || onlyIds.has(n.id)))
    .sort((a, b) => SORTS[sort][1](a, b, scores) || a.license_year - b.license_year)
  if (found && sort === 'fit') {
    const at = new Map([...found.ids].map((id, i) => [id, i]))
    shown.sort((a, b) => at.get(a.id) - at.get(b.id))
  }
  // 좋아요·별점 순일 때만 그 숫자를 줄에 붙인다
  const scoreOf = (n) => {
    const s = scores[n.id]
    if (sort === 'likes' && s?.likes) return ` · ♥ ${s.likes}`
    if (sort === 'stars' && s?.avg) return ` · ★ ${s.avg.toFixed(1)} (${s.reviews})`
    return ''
  }

  // 걸어서 30분이 넘거나, 기준 장소가 그 집 자신이면(성심당) 거리 줄을 뺀다
  const d = picked && distFrom(picked)
  const dist = d && d.min <= 30 && !(d.m <= 50 && picked.name.includes(d.from)) ? d : null

  // 점 모양 다시 그리기: 확대 정도에 맞는 크기, 고른 집만 강조
  // mapRef: { radius() 지금 확대에 맞는 점 크기, focus(lat, lng) 그 집으로 확대 } — 카카오·Leaflet 둘 다 같은 모양
  function paintDots() {
    const m = mapRef.current
    if (!m) return
    const r = m.radius()
    dots.current.forEach((paint, id) => paint(id === pickedId.current, r))
  }

  // 집을 고르면 카드가 아래에서 올라온다. 그동안만 지도가 화면 위에 붙고, 보던 목록 자리는 그대로 둔다.
  // 지도보다 위를 보고 있을 때만(지도가 화면 중간에 있을 때) 지도가 맨 위에 오게 조금 내려간다
  function pick(n) {
    pickedId.current = n.id
    paintDots()
    setPicked(n)
    setCourse(null)
    const view = topRef.current?.closest('.view')
    if (!view) return
    setRoom({ view: view.clientHeight, map: mapEl.current?.offsetHeight || 0 })
    const mapTop = topRef.current.offsetTop - view.offsetTop // 지도가 원래 놓인 자리 (스크롤 칸 맨 위에서부터)
    if (view.scrollTop < mapTop) view.scrollTo({ top: mapTop, behavior: 'smooth' })
    sheetRef.current?.scrollTo({ top: 0 })
  }
  // 카드 창을 닫는다. 보던 목록이 그 자리에 그대로 있다
  function unpick() {
    pickedId.current = null
    paintDots()
    setPicked(null)
    setCourse(null)
  }

  // 목록의 첫 줄이 위에 붙은 메뉴 바로 아래에 오게 옮긴다
  function toListTop(behavior, onlyUp) {
    const view = listRef.current?.closest('.view')
    if (!view) return
    const top = listRef.current.offsetTop - view.offsetTop - headRef.current.offsetHeight
    if (!onlyUp || view.scrollTop > top) view.scrollTo({ top, behavior })
  }
  // 업종을 바꾼다. 목록을 내려 보던 중이면 새 목록의 처음부터 보여 준다
  function changeCat(c) {
    unpick()
    setCat(c)
    toListTop('auto', true)
  }

  function goTo(n) {
    mapRef.current?.focus(n.lat, n.lng)
    pick(n)
  }
  // 검색에서 고른 집
  function goFound(n) {
    setDrop(false)
    document.activeElement?.blur() // 휴대폰 자판을 내린다
    goTo(n)
  }

  // 검색은 대전 전체에서 찾도록 다른 필터를 푼다
  function openSearch() {
    unpick()
    toListTop('auto', true)
    setGu('전체')
    setCat('전체')
    setFavOnly(false)
    setQ('')
  }
  function closeSearch() {
    setQ(null)
    setFound(null)
    setDrop(false)
    if (sort === 'fit') setSort('old')
  }
  // 엔터: 가게 이름이 맞는 집이 하나뿐이면 그 집으로, 아니면 모두 보기
  function submitSearch(e) {
    e.preventDefault()
    const named = hits.filter((h) => h.rank === 0)
    const one = hits.length === 1 ? hits[0] : named.length === 1 ? named[0] : null
    if (one) goFound(one.n)
    else showAll()
  }
  function showAll() {
    if (!hits.length) return
    setDrop(false)
    toListTop('auto', true)
    document.activeElement?.blur()
    setPicked(null) // 앞서 고른 집 카드를 치운다
    pickedId.current = null
    setFound({ q: q.trim(), ids: new Set(hits.map((h) => h.n.id)) })
    setSort('fit')
  }

  // 코스를 펴고 카드 창 안에서 그 자리로 내려간다 (바깥 목록은 움직이지 않는다)
  function openCourse() {
    if (!course) setCourse(buildCourses(picked))
    requestAnimationFrame(() => {
      const sheet = sheetRef.current
      if (sheet && courseRef.current) sheet.scrollTo({ top: courseRef.current.offsetTop - 8, behavior: 'smooth' })
    })
  }

  // 카드 창이 떠 있는 동안: 화면 크기가 바뀌면 다시 재고, Esc 로 닫는다
  useEffect(() => {
    if (!picked) return
    const view = topRef.current?.closest('.view')
    const measure = () => view && setRoom({ view: view.clientHeight, map: mapEl.current?.offsetHeight || 0 })
    const onKey = (e) => e.key === 'Escape' && unpick()
    window.addEventListener('resize', measure)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('resize', measure)
      window.removeEventListener('keydown', onKey)
    }
  }, [picked])

  useEffect(() => {
    const el = mapEl.current
    if (!el || !list) return
    const rows = list.filter(
      (n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat) && (!onlyIds || onlyIds.has(n.id)),
    )
    const inGu = (f) => gu === '전체' || f.properties.name === gu
    let alive = true
    let undo = () => {}

    function drawKakao(k) {
      const m = new k.maps.Map(el, { center: new k.maps.LatLng(36.34, 127.4), level: 8 })
      const LL = (lat, lng) => new k.maps.LatLng(lat, lng)
      loadGu().then((g) => {
        if (!alive || !g) return
        g.features.filter(inGu).forEach((f) =>
          rings(f.geometry).forEach(
            (ring) =>
              new k.maps.Polyline({ map: m, path: ring.map(([x, y]) => LL(y, x)), strokeWeight: 2.5, strokeColor: '#1F4FB4', strokeOpacity: 0.8, strokeStyle: 'dash' }),
          ),
        )
      })
      dots.current = new Map()
      const ovs = []
      rows.forEach((n) => {
        const d = document.createElement('div')
        d.className = 'kdot'
        d.title = `${n.name} · ${n.license_year}`
        d.onclick = () => pick(n)
        const ov = new k.maps.CustomOverlay({ position: LL(n.lat, n.lng), content: d, xAnchor: 0.5, yAnchor: 0.5, zIndex: 1 })
        ovs.push(ov)
        dots.current.set(n.id, (on, r) => {
          d.className = on ? 'kdot on' : 'kdot'
          d.style.width = d.style.height = `${(on ? r + 4 : r) * 2}px`
          ov.setZIndex(on ? 10 : 1)
        })
      })
      const cl =
        k.maps.MarkerClusterer &&
        new k.maps.MarkerClusterer({ map: m, averageCenter: true, minLevel: 6, gridSize: 56, calculator: [10, 40], styles: [CLUSTER(26, '#EC8A2A'), CLUSTER(31, '#D9691A'), CLUSTER(36, '#B04A10')] })
      if (cl) cl.addMarkers(ovs)
      else ovs.forEach((ov) => ov.setMap(m))
      mapRef.current = {
        radius: () => kakaoRadius(m.getLevel()),
        focus: (lat, lng) => {
          m.setLevel(3)
          m.setCenter(LL(lat, lng))
        },
      }
      k.maps.event.addListener(m, 'zoom_changed', paintDots)
      paintDots()
      const t = setTimeout(() => {
        if (!alive) return
        m.relayout()
        if (rows.length) {
          const b = new k.maps.LatLngBounds()
          rows.forEach((n) => b.extend(LL(n.lat, n.lng)))
          // 멀리 떨어진 몇 곳 때문에 너무 멀어지지 않게: 다 맞춘 뒤 대전 시내가 보이는 정도(8)까지만
          const cap = () => {
            k.maps.event.removeListener(m, 'idle', cap)
            const lv = Math.min(Math.max(m.getLevel(), 3), 8)
            if (lv !== m.getLevel()) m.setLevel(lv)
          }
          k.maps.event.addListener(m, 'idle', cap)
          m.setBounds(b, 20, 20, 20, 20)
        }
      }, 60)
      undo = () => {
        clearTimeout(t)
        cl?.clear()
        el.innerHTML = ''
      }
    }

    function drawLeaflet(L) {
      const m = L.map(el).setView([36.34, 127.4], 11)
      L.tileLayer(TILE, { attribution: ATTR, maxZoom: 19 }).addTo(m)
      loadGu().then((g) => {
        if (!alive || !g) return
        L.geoJSON(g, { filter: inGu, style: { color: '#1F4FB4', weight: 2.5, fill: false, opacity: 0.8, dashArray: '6 5' } }).addTo(m)
      })
      dots.current = new Map()
      rows.forEach((n) => {
        const dot = L.circleMarker([n.lat, n.lng], { ...DOT, radius: dotRadius(m.getZoom()) })
          .bindTooltip(`${n.name} · ${n.license_year}`)
          .on('click', () => pick(n))
          .addTo(m)
        dots.current.set(n.id, (on, r) => {
          dot.setStyle(on ? DOT_ON : DOT)
          dot.setRadius(on ? r + 4 : r)
          if (on) dot.bringToFront()
        })
      })
      mapRef.current = { radius: () => dotRadius(m.getZoom()), focus: (lat, lng) => m.setView([lat, lng], 16) }
      m.on('zoomend', paintDots)
      paintDots()
      const t = setTimeout(() => {
        if (!alive) return
        m.invalidateSize()
        if (rows.length) m.fitBounds(rows.map((n) => [n.lat, n.lng]), { padding: [20, 20], maxZoom: 15 })
      }, 60)
      undo = () => {
        clearTimeout(t)
        m.remove()
      }
    }

    loadKakao().then((k) => {
      if (!alive) return
      if (k) drawKakao(k)
      else if (window.L) drawLeaflet(window.L)
      else setNoMap(true)
    })
    return () => {
      alive = false
      undo()
      mapRef.current = null
      dots.current = new Map()
    }
  }, [list, gu, cat, onlyIds])

  return (
    <>
      {/* 카드 창: 고른 집의 카드가 화면 아래에서 올라온다. 지도와 같이 보이고, 닫으면 보던 목록 자리 그대로다.
          맨 위에 붙어 다니는 높이 0 칸 안에 화면 높이만큼의 자리를 잡고, 그 바닥에 창을 놓는다 */}
      <div className="msheet-at">
        {picked && (
          <div className="msheet-in" style={{ height: room.view }}>
            {/* 지도 바로 아래부터 바닥까지 꽉 채운다 (카드가 짧아도 빈틈으로 목록이 비치지 않게 높이를 고정한다).
                지도 위 여백 10 + 지도 + 틈 6. 화면이 작으면 지도 아래쪽을 조금 덮더라도 화면의 절반은 쓴다 */}
            <div className="msheet" ref={sheetRef} key={picked.id} style={{ height: Math.max(room.view - room.map - 16, room.view * 0.52) }}>
              {/* 창 안을 내려도 닫기 버튼은 위에 붙어 있다 */}
              <div className="msheet-top">
                <button type="button" aria-label="카드 닫기" onClick={unpick}>
                  <Ico name="close" />
                </button>
              </div>
              <NopoCard
                nopo={picked}
                label="지도에서 고른 집"
                distance={dist && fmtDist(dist)}
                onSave={needLogin}
                onDetail={openDetail}
                heart
                saved={favOnly}
                thumb={repThumb(picked)}
              />
              <button type="button" className="cta" style={{ margin: '8px 0 0', width: '100%' }} onClick={openCourse}>
                이 집으로 코스 보기
              </button>
              {course && (
                <div ref={courseRef} style={{ paddingTop: 8 }}>
                  {course[0].spots ? <CourseSwipe key={picked.id} courses={course} /> : <p className="muted">이 근처엔 걸어서 갈 카페·놀거리가 없네유.</p>}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
      {/* 목록을 내려도 검색·찜·지역 줄과 업종 그림 메뉴는 화면 위에 붙어 있다 */}
      <div className="mhead" ref={headRef}>
      {q !== null ? (
        <form className="mfind" role="search" onSubmit={submitSearch} onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setDrop(false)}>
          <Ico name="search" />
          <input
            autoFocus
            type="search"
            enterKeyHint="search"
            aria-label="노포 찾기"
            placeholder="가게 이름, 메뉴 이름"
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setDrop(true)
              setFound(null)
              if (sort === 'fit') setSort('old')
            }}
            onFocus={() => setDrop(true)}
            onClick={() => setDrop(true)}
            onKeyDown={(e) => e.key === 'Escape' && closeSearch()}
          />
          <button type="button" aria-label="검색 닫기" onClick={closeSearch}>
            <Ico name="close" />
          </button>
          {drop && q.trim() && list && (
            // 누르는 순간 입력창이 포커스를 잃으면(iPhone·Safari) 목록이 먼저 닫혀 눌리지 않는다
            <div className="drop" onMouseDown={(e) => e.preventDefault()}>
              {hits.slice(0, 6).map(({ n, dish }) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => goFound(n)}
                >
                  <b>{n.name}</b>
                  <small>
                    {n.district} {n.dong} · {dish || n.menu || n.category}
                  </small>
                </button>
              ))}
              {hits.length > 1 && (
                <button type="button" className="all" onClick={showAll}>
                  {hits.length}곳 모두 지도에서 보기
                </button>
              )}
              {hits.length === 0 && <p>찾는 노포가 없어유. 다른 말로 찾아 봐유.</p>}
            </div>
          )}
        </form>
      ) : (
      <div className="fil">
        <button type="button" className="sch" aria-label="노포 찾기" onClick={openSearch}>
          <Ico name="search" />
        </button>
        {/* 찜한 곳만 보기: 누르면 구·업종 필터를 풀고 지도 밑 목록에 찜한 곳이 쭉 나온다 */}
        <button
          type="button"
          className={`fav${favOnly ? ' on' : ''}`}
          aria-pressed={favOnly}
          onClick={() => {
            unpick() // 목록이 바뀌면 앞서 고른 집 카드를 치운다
            toListTop('auto', true)
            if (!favOnly) {
              setGu('전체')
              setCat('전체')
            }
            setFavOnly(!favOnly)
          }}
        >
          ♥ 찜한 곳
        </button>
        <select className={gu === '전체' ? '' : 'on'} aria-label="지역" value={gu} onChange={(e) => (unpick(), setGu(e.target.value), toListTop('auto', true))}>
          {GUS.map((g) => (
            <option key={g} value={g}>
              {g === '전체' ? '대전 전체' : g}
            </option>
          ))}
        </select>
      </div>
      )}
      {/* 업종 그림 메뉴 (배달앱처럼 그림을 눌러 고른다). 한 줄이고 옆으로 밀어 넘긴다 */}
      <div className="catg" ref={catRef}>
        {CATS.map((c) => (
          <button key={c} type="button" className={c === cat ? 'on' : ''} onClick={() => changeCat(c)}>
            <CatIcon cat={c} />
            {c}
          </button>
        ))}
      </div>
      </div>
      <div ref={topRef} />
      {/* 집을 골랐을 때만(on) 지도가 화면 위에 붙는다. 평소에는 목록과 같이 올라간다. 지도 라이브러리가 지도 칸의 위치 속성을 직접 바꾸므로, 붙이는 일은 바깥 칸이 맡는다 */}
      <div className={`mpin${picked ? ' on' : ''}`}>
        {/* 지도 라이브러리가 이 칸을 통째로 쓰므로 React 는 안을 건드리지 않는다 */}
        <div className="lmap" ref={mapEl} />
      </div>
      {noMap && (
        <p className="muted" style={{ padding: 16 }}>
          지도를 불러오지 못했어유. 아래 목록에서 골라 주셔유.
        </p>
      )}
      <div className="mlist" ref={listRef}>
        {/* 수를 누르면 목록이 위에 붙은 메뉴 바로 아래로 오게 내려가고, 오른쪽에서 정렬 순서를 고른다 */}
        <div className="sec">
          <button type="button" onClick={() => toListTop('smooth')}>
            {list ? `${found ? `'${found.q}' ` : favOnly ? '찜한 곳 ' : ''}${shown.length}곳` : error ? '목록을 못 불러왔어유' : '불러오는 중…'} {favOnly && !me && <small>예시</small>}
          </button>
          <select aria-label="정렬 순서" value={sort} onChange={(e) => changeSort(e.target.value)}>
            {Object.entries(SORTS).filter(([k]) => k !== 'fit' || found).map(([k, [label]]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </div>
        {shown.slice(0, limit).map((n) => (
          <div
            key={n.id}
            className="row"
            onClick={() => goTo(n)}
          >
            <b>{n.name}</b>
            {repThumb(n) && <img className="th" src={repThumb(n)} alt="손님이 올린 사진" />}
            <span className="y">{n.license_year}</span>
            <p>
              {n.district} {n.dong} · {n.menu || n.category}{scoreOf(n)}
            </p>
          </div>
        ))}
        {favOnly && me && myFavs?.size === 0 && <p className="muted">아직 찜한 곳이 없어유. 카드의 ♡를 눌러 봐유.</p>}
        {shown.length > limit && (
          <button type="button" className="more" onClick={() => setLimit(limit + 30)}>
            더 보기 ({shown.length - limit}곳 남음)
          </button>
        )}
      </div>
    </>
  )
}
