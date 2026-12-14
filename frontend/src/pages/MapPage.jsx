// 골목지도: 구·업종 필터로 노포 찾기 (기획서 MVP 지도 필터). 1차 시연 프로토타입과 같다.
// AI 없이 /api/nopo 만 쓴다. 지도는 임시로 Leaflet + OpenStreetMap (카카오맵 키가 생기면 바꿈).
import { useEffect, useRef, useState } from 'react'
import CatIcon from '../components/CatIcon.jsx'
import NopoCard from '../components/NopoCard.jsx'
import { CourseReceipt } from '../components/Course.jsx'
import { buildCourse, distFrom, fmtDist, useNopo } from '../lib/shared.js'

const GUS = ['전체', '동구', '중구', '서구', '유성구', '대덕구']
const CATS = ['전체', '밥·국', '고기', '면', '해산물', '중식', '주점', '분식', '제과']
const TILE = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTR = '&copy; OpenStreetMap contributors'

let guPromise = null
const loadGu = () => (guPromise ||= fetch('/data/gu.json').then((r) => r.json()).catch(() => null))

export default function MapPage({ needLogin, openDetail }) {
  const { list, error } = useNopo()
  const [gu, setGu] = useState('전체')
  const [cat, setCat] = useState('전체')
  const [picked, setPicked] = useState(null)
  const [course, setCourse] = useState(null)
  const mapEl = useRef(null)
  const mapRef = useRef(null)
  const infoRef = useRef(null)

  const shown = (list || [])
    .filter((n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat))
    .sort((a, b) => b.years - a.years)

  function pick(n) {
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
        style: { color: '#1F4FB4', weight: 1.5, fill: false, opacity: 0.7 },
      }).addTo(m)
    })
    const rows = list
      .filter((n) => (gu === '전체' || n.district === gu) && (cat === '전체' || n.category === cat))
    rows.forEach((n) =>
      L.circleMarker([n.lat, n.lng], { radius: 5, color: '#fff', weight: 1.5, fillColor: '#1F4FB4', fillOpacity: 0.9 })
        .bindTooltip(`${n.name} · ${n.license_year}`)
        .on('click', () => pick(n))
        .addTo(m),
    )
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
    }
  }, [list, gu, cat])

  return (
    <>
      <div className="fil">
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
      <p className="fnote">필터 항목은 추후 정해요. 지금은 구와 업종으로 찾아요.</p>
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
          {list ? `${shown.length}곳` : error ? '목록을 못 불러왔어유' : '불러오는 중…'} <small>오래된 순</small>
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
