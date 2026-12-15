// 도보 코스 "코스 영수증" (기획서 5-2 ⑤). 1차 시연 프로토타입과 같다.
// 코스 고르기는 lib/shared.js 의 buildCourse.
import { Fragment, useEffect, useRef, useState } from 'react'
import { ATTR, TILE, toMin, walkMin } from '../lib/shared.js'
import { loadKakao } from '../lib/kakao.js'
import { api, useMe } from '../lib/me.js'

function CourseMap({ stops, walks }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let alive = true
    let undo = () => {}
    // 실제 걷는 길이 있으면 그 길을, 없으면 들르는 곳끼리 곧게 잇는다
    const line = stops.flatMap((p, i) => [p, ...(walks[i]?.path || []).map(([lat, lng]) => ({ lat, lng }))])

    function drawKakao(k) {
      const LL = (p) => new k.maps.LatLng(p.lat, p.lng)
      const m = new k.maps.Map(el, { center: LL(stops[0]), level: 3 })
      m.setZoomable(false) // 휠로 화면을 내리다 지도가 확대되지 않게
      new k.maps.Polyline({ map: m, path: line.map(LL), strokeWeight: 5, strokeColor: '#141414', strokeOpacity: 0.68, strokeStyle: 'shortdash' })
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
        line.forEach((p) => b.extend(LL(p)))
        m.setBounds(b, 30, 30, 30, 30)
      }
      return fit
    }

    function drawLeaflet(L) {
      const ll = line.map((p) => [p.lat, p.lng])
      const m = L.map(el, { scrollWheelZoom: false, zoomControl: false }).setView(ll[0], 16)
      L.tileLayer(TILE, { attribution: ATTR, maxZoom: 19 }).addTo(m)
      L.polyline(ll, { color: '#141414', weight: 5, opacity: 0.68, dashArray: '8 7' }).addTo(m)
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
  }, [stops, walks])
  return <div className="cmap" ref={ref} />
}

// 카카오맵 걷는 길찾기 주소: 들르는 곳을 순서대로 넣는다 (출발/경유/도착)
const kakaoWalk = (stops) =>
  'https://map.kakao.com/link/by/walk/' + stops.map((p) => `${encodeURIComponent(p.n.replace(/[,/]/g, ' '))},${p.lat},${p.lng}`).join('/')

// "코스 저장": 로그인한 사람만. 한 번 더 누르면 저장을 푼다. 다른 코스로 바뀌면 새로 그리도록 부르는 쪽이 key 를 준다
// id: 저장한 코스 목록에서 이미 저장된 코스의 번호, onRemove: 지운 뒤 목록에서 빼기
function SaveCourse({ course, id, onRemove }) {
  const { me, needLogin, toast } = useMe()
  const [savedId, setSavedId] = useState(id ?? null)
  const [busy, setBusy] = useState(false)
  async function click() {
    if (!me) return needLogin()
    setBusy(true)
    try {
      if (savedId != null) {
        await api(`/me/courses/${savedId}`, { method: 'DELETE' })
        setSavedId(null)
        toast('저장한 코스를 지웠어유')
        onRemove?.()
      } else {
        setSavedId((await api('/me/courses', { method: 'POST', body: course.key })).id)
        toast('저장했어유. 코스 탭에서 볼 수 있어유')
      }
    } catch (e) {
      toast(e.message)
    }
    setBusy(false)
  }
  const on = me && savedId != null
  return (
    <button type="button" data-csave aria-pressed={!!on} disabled={busy} onClick={click}>
      {busy ? '잠깐만유…' : onRemove ? '저장한 코스 지우기' : on ? '저장됨 ✓' : '코스 저장'}
    </button>
  )
}

// note: 아래 안내 문구를 바꿀 때 (미리 짠 인기 코스용)
export function CourseReceipt({ course, title, onOther, savedId, onRemove, note }) {
  const pts = course.stops
  const { walks } = course // 미리 계산해 둔 실제 걷는 길 (pipeline/make_walks.py)
  const legs = pts.map((p, i) =>
    i === 0 ? null : walks[i - 1] ? toMin(walks[i - 1].m) : walkMin(pts[i - 1], p),
  )
  const total = legs.reduce((a, b) => a + (b || 0), 0)
  return (
    <div className="course">
      <div className="hd">
        <b>{title || `${course.nopo.name}에서 시작하는 코스`}</b>
        <small>
          걷는 시간만 약 {total}분 · {pts.length}곳
        </small>
      </div>
      <CourseMap stops={pts} walks={walks} />
      <a className="kmap" href={kakaoWalk(pts)} target="_blank" rel="noopener noreferrer">
        카카오맵에서 이 경로 보기 ›
      </a>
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
        {note || '들를 곳은 걸어서 15분 안의 명소예요.'}{' '}
        {walks.includes(null)
          ? '걷는 시간은 일부 구간을 직선거리로 어림잡은 값이에요.'
          : '선과 걷는 시간은 실제 걷는 길 기준이고, 신호 대기와 머무는 시간은 빠져 있어요.'}{' '}
        영업시간과 쉬는 날은 방문 전에 확인해 주세요.
        <br />길 정보{' '}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
          © OpenStreetMap contributors
        </a>
      </p>
      {course.key && (
        <div className={`act${onOther ? '' : ' one'}`}>
          {onOther && (
            <button type="button" onClick={onOther}>
              다른 코스
            </button>
          )}
          <SaveCourse course={course} id={savedId} onRemove={onRemove} />
        </div>
      )}
    </div>
  )
}
