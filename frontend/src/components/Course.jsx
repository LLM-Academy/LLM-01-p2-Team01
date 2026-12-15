// 도보 코스 "코스 영수증" (기획서 5-2 ⑤). 1차 시연 프로토타입과 같다.
// 코스 고르기는 lib/shared.js 의 buildCourse.
import { Fragment, useEffect, useRef } from 'react'
import { ATTR, TILE, walkMin } from '../lib/shared.js'
import { loadKakao } from '../lib/kakao.js'

function CourseMap({ stops }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let alive = true
    let undo = () => {}

    function drawKakao(k) {
      const LL = (p) => new k.maps.LatLng(p.lat, p.lng)
      const m = new k.maps.Map(el, { center: LL(stops[0]), level: 3 })
      m.setZoomable(false) // 휠로 화면을 내리다 지도가 확대되지 않게
      new k.maps.Polyline({ map: m, path: stops.map(LL), strokeWeight: 4, strokeColor: '#141414', strokeStyle: 'dash' })
      stops.forEach((p, i) => {
        const d = document.createElement('div')
        d.className = `pin p-${p.t}`
        d.title = p.n
        d.textContent = i + 1
        new k.maps.CustomOverlay({ map: m, position: LL(p), content: d, xAnchor: 0.5, yAnchor: 0.5 })
      })
      const fit = () => {
        if (!el.isConnected || !el.offsetWidth) return
        m.relayout()
        const b = new k.maps.LatLngBounds()
        stops.forEach((p) => b.extend(LL(p)))
        m.setBounds(b, 30, 30, 30, 30)
      }
      return fit
    }

    function drawLeaflet(L) {
      const ll = stops.map((p) => [p.lat, p.lng])
      const m = L.map(el, { scrollWheelZoom: false, zoomControl: false }).setView(ll[0], 16)
      L.tileLayer(TILE, { attribution: ATTR, maxZoom: 19 }).addTo(m)
      L.polyline(ll, { color: '#141414', weight: 4, dashArray: '8 7' }).addTo(m)
      stops.forEach((p, i) =>
        L.marker([p.lat, p.lng], {
          icon: L.divIcon({ className: '', html: `<div class="pin p-${p.t}">${i + 1}</div>`, iconSize: [26, 26], iconAnchor: [13, 13] }),
        })
          .bindTooltip(p.n)
          .addTo(m),
      )
      undo = () => m.remove()
      return () => {
        if (!el.isConnected || !el.offsetWidth) return
        m.invalidateSize()
        m.fitBounds(ll, { padding: [30, 30], maxZoom: 17 })
      }
    }

    loadKakao().then((k) => {
      if (!alive || !(k || window.L)) return
      const fit = k ? drawKakao(k) : drawLeaflet(window.L)
      fit()
      const t = setTimeout(fit, 150)
      const ro = new ResizeObserver(fit)
      ro.observe(el)
      const off = undo
      undo = () => {
        clearTimeout(t)
        ro.disconnect()
        off()
        el.innerHTML = ''
      }
    })
    return () => {
      alive = false
      undo()
    }
  }, [stops])
  return <div className="cmap" ref={ref} />
}

// note: 아래 안내 문구를 바꿀 때 (미리 짠 인기 코스용)
export function CourseReceipt({ course, title, onOther, onSave, saved, note }) {
  const pts = course.stops
  const legs = pts.map((p, i) => (i === 0 ? null : walkMin(pts[i - 1], p)))
  const total = legs.reduce((a, b) => a + (b || 0), 0)
  return (
    <div className="course">
      <div className="hd">
        <b>{title || `${course.nopo.name}에서 시작하는 코스`}</b>
        <small>
          걷는 시간 약 {total}분 · {pts.length}곳
        </small>
      </div>
      <CourseMap stops={pts} />
      <ol>
        {pts.map((p, i) => (
          <Fragment key={p.n + i}>
            {legs[i] != null && <div className="leg">걸어서 약 {legs[i]}분</div>}
            <li>
              <span className={`pin p-${p.t}`}>{i + 1}</span>
              <div>
                <b>{p.n}</b>
                <small>{p.c}</small>
              </div>
            </li>
          </Fragment>
        ))}
      </ol>
      <p className="disc">
        {note || '카페·놀거리는 시연용 예시예요. 실제로는 코스 AI가 그때 검색해 영업시간이 확인된 곳만 넣어요. 길은 대략이고 시간은 예상이에요.'}
      </p>
      {(onOther || onSave) && (
        <div className="act">
          <button type="button" onClick={onOther}>
            다른 코스
          </button>
          <button type="button" data-csave onClick={onSave}>
            {saved ? '저장됨' : '코스 저장'}
          </button>
        </div>
      )}
    </div>
  )
}
