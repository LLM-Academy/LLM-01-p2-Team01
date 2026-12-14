// 골목지도: 구·업종 필터로 노포 찾기 (기획서 MVP 지도 필터). 1차 시연 프로토타입과 같다.
// AI 없이 /api/nopo 만 쓴다. 지도는 임시로 Leaflet + OpenStreetMap, 바탕은 흐린 회색 (카카오맵 키가 생기면 바꿈).
import { useEffect, useRef, useState } from 'react'
import CatIcon from '../components/CatIcon.jsx'
import NopoCard from '../components/NopoCard.jsx'
import { CourseReceipt } from '../components/Course.jsx'
import { repThumb } from '../lib/dex.js'
import mock from '../mocks/book.json'
import { ATTR, TILE, buildCourse, distFrom, fmtDist, useNopo } from '../lib/shared.js'

// 찜한 곳: 로그인과 /api/favorites 가 생기기 전까지는 예시 목록(mocks/book.json)을 쓴다
const FAV_IDS = new Set(mock.favorites)
const GUS = ['전체', '동구', '중구', '서구', '유성구', '대덕구']
const CATS = ['전체', '밥·국', '고기', '면', '해산물', '중식', '주점', '분식', '제과']
// 노포 점: 지도를 키울수록 점도 커진다. 고른 집은 더 크고 까맣게
const dotRadius = (zoom) => (zoom >= 15 ? 11 : zoom >= 13 ? 9 : 7)
const DOT = { color: '#fff', weight: 2, fillColor: '#D8262F', fillOpacity: 0.95 }
const DOT_ON = { color: '#F3C21B', weight: 3.5, fillColor: '#141414', fillOpacity: 1 }

let guPromise = null
const loadGu = () => (guPromise ||= fetch('/data/gu.json').then((r) => r.json()).catch(() => null))

export default function MapPage({ needLogin, openDetail }) {
  const { list, error } = useNopo()
  const [gu, setGu] = useState('전체')
  const [cat, setCat] = useState('전체')
  const [favOnly, setFavOnly] = useState(false) // "♥ 찜한 곳"을 눌렀는지. 켜면 지도와 아래 목록이 찜한 곳만 남는다
  const [picked, setPicked] = useState(null)
  const [course, setCourse] = useState(null)
  const mapEl = useRef(null)
  const mapRef = useRef(null)
  const infoRef = useRef(null)
  const dots = useRef(new Map()) // 노포 id → 지도 위의 점
  const pickedId = useRef(null)

  const shown = (list || [])
    .filter((n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat) && (!favOnly || FAV_IDS.has(n.id)))
    .sort((a, b) => b.years - a.years)

  // 점 모양 다시 그리기: 확대 정도에 맞는 크기, 고른 집만 강조
  function paintDots() {
    const m = mapRef.current
    if (!m) return
    const r = dotRadius(m.getZoom())
    dots.current.forEach((dot, id) => {
      const on = id === pickedId.current
      dot.setStyle(on ? DOT_ON : DOT)
      dot.setRadius(on ? r + 4 : r)
      if (on) dot.bringToFront()
    })
  }

  function pick(n) {
    pickedId.current = n.id
    paintDots()
    setPicked(n)
    setCourse(null)
    requestAnimationFrame(() => infoRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  useEffect(() => {
    const L = window.L
    if (!L || !mapEl.current || !list) return
    const m = L.map(mapEl.current).setView([36.34, 127.4], 11)
    mapRef.current = m
    L.tileLayer(TILE, { attribution: ATTR, maxZoom: 19 }).addTo(m)
    let alive = true
    loadGu().then((g) => {
      if (!alive || !g) return
      L.geoJSON(g, {
        filter: (f) => gu === '전체' || f.properties.name === gu,
        style: { color: '#1F4FB4', weight: 2.5, fill: false, opacity: 0.8, dashArray: '6 5' },
      }).addTo(m)
    })
    const rows = list
      .filter((n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat) && (!favOnly || FAV_IDS.has(n.id)))
    dots.current = new Map()
    rows.forEach((n) =>
      dots.current.set(
        n.id,
        L.circleMarker([n.lat, n.lng], { ...DOT, radius: dotRadius(m.getZoom()) })
          .bindTooltip(`${n.name} · ${n.license_year}`)
          .on('click', () => pick(n))
          .addTo(m),
      ),
    )
    m.on('zoomend', paintDots)
    paintDots()
    const t = setTimeout(() => {
      if (!alive) return
      m.invalidateSize()
      if (rows.length) m.fitBounds(rows.map((n) => [n.lat, n.lng]), { padding: [20, 20], maxZoom: 15 })
    }, 60)
    return () => {
      alive = false
      clearTimeout(t)
      m.remove()
      mapRef.current = null
      dots.current = new Map()
    }
  }, [list, gu, cat, favOnly])

  return (
    <>
      <div className="fil">
        {/* 찜한 곳만 보기: 누르면 구·업종 필터를 풀고 지도 밑 목록에 찜한 곳이 쭉 나온다 */}
        <button
          type="button"
          className={`fav${favOnly ? ' on' : ''}`}
          aria-pressed={favOnly}
          onClick={() => {
            if (!favOnly) {
              setGu('전체')
              setCat('전체')
            }
            setFavOnly(!favOnly)
          }}
        >
          ♥ 찜한 곳
        </button>
        {GUS.map((g) => (
          <button key={g} type="button" className={g === gu ? 'on' : ''} onClick={() => setGu(g)}>
            {g === '전체' ? '대전 전체' : g}
          </button>
        ))}
      </div>
      {/* 업종 그림 메뉴 (배달앱처럼 그림을 눌러 고른다) */}
      <div className="catg">
        {CATS.map((c) => (
          <button key={c} type="button" className={c === cat ? 'on' : ''} onClick={() => setCat(c)}>
            <CatIcon cat={c} />
            {c}
          </button>
        ))}
      </div>
      <div className="lmap" ref={mapEl}>
        {!window.L && (
          <p className="muted" style={{ padding: 16 }}>
            지도를 불러오지 못했어유. 아래 목록에서 골라 주셔유.
          </p>
        )}
      </div>
      <div className="minfo" ref={infoRef}>
        {picked && (
          <>
            <NopoCard
              nopo={picked}
              label="지도에서 고른 집"
              why={`${picked.dong} ${picked.years}년 노포`}
              distance={fmtDist(distFrom(picked))}
              onSave={needLogin}
              onDetail={openDetail}
              heart
              saved={FAV_IDS.has(picked.id)}
              thumb={repThumb(picked)}
            />
            <button type="button" className="cta" style={{ margin: '8px 0 0', width: '100%' }} onClick={() => setCourse({ ...buildCourse(picked, 0), off: 0 })}>
              이 집으로 코스 보기
            </button>
            {course && (
              <div style={{ marginTop: 8 }}>
                {course.spots ? (
                  <>
                  <CourseReceipt
                    course={course}
                    onOther={() =>
                      course.more
                        ? setCourse({ ...buildCourse(picked, course.off + 2), off: course.off + 2 })
                        : setCourse({ ...course, none: true })
                    }
                    onSave={needLogin}
                  />
                  {course.none && <p className="muted">이 근처엔 다른 데가 없네유.</p>}
                  </>
                ) : (
                  <p className="muted">이 근처엔 걸어서 갈 카페·놀거리가 없네유.</p>
                )}
              </div>
            )}
          </>
        )}
      </div>
      <div className="mlist">
        <p className="sec" style={{ padding: '14px 0 2px' }}>
          {list ? `${favOnly ? '찜한 곳 ' : ''}${shown.length}곳` : error ? '목록을 못 불러왔어유' : '불러오는 중…'} <small>{favOnly ? '예시 · 오래된 순' : '오래된 순'}</small>
        </p>
        {shown.slice(0, 30).map((n) => (
          <div
            key={n.id}
            className="row"
            onClick={() => {
              mapRef.current?.setView([n.lat, n.lng], 16)
              pick(n)
            }}
          >
            <b>{n.name}</b>
            {repThumb(n) && <img className="th" src={repThumb(n)} alt="대표 사진" />}
            <span className="y">{n.license_year}</span>
            <p>
              {n.district} {n.dong} · {n.menu || n.category} · 인허가 기준 {n.years}년
            </p>
          </div>
        ))}
      </div>
    </>
  )
}
