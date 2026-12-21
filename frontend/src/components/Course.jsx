// 도보 코스 "코스 영수증" (기획서 5-2 ⑤). 1차 시연 프로토타입과 같다.
// 코스 고르기는 lib/shared.js 의 buildCourse·buildCourses.
import { useEffect, useRef, useState } from 'react'
import CardRow from './CardRow.jsx'
import { ATTR, TILE, kakaoWalk, naverWalk, toMin, walkMin } from '../lib/shared.js'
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
        m.setBounds(b, 16, 20, 16, 20)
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
  // 작은 지도를 누르면 카카오맵이 이 코스 걷는 길을 크게 보여 준다
  return (
    <div className="cmap-wrap">
      <div className="cmap" ref={ref} />
      <a className="cmap-big" href={kakaoWalk(stops)} target="_blank" rel="noopener noreferrer" aria-label="카카오맵에서 이 코스 크게 보기">
        <span>카카오맵에서 크게 보기 ↗</span>
      </a>
    </div>
  )
}

// "코스 저장": 로그인한 사람만. 한 번 더 누르면 저장을 푼다. 다른 코스로 바뀌면 새로 그리도록 부르는 쪽이 key 를 준다
// id: 저장한 코스 목록에서 이미 저장된 코스의 번호, onRemove: 지운 뒤 목록에서 빼기
function SaveCourse({ course, id, onRemove }) {
  const { me, needLogin, toast } = useMe()
  const [savedId, setSavedId] = useState(id ?? null)
  const [busy, setBusy] = useState(false)
  useEffect(() => setSavedId(id ?? null), [id]) // 저장했는지는 화면을 그린 뒤에 알게 될 수 있다 (인기 코스)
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

// 노포 하나로 짠 코스: "다른 코스"를 누르면 옆에 카드가 하나 붙고 그리로 넘어간다. 앞의 코스는 옆으로 넘겨 다시 본다
// courses: lib/shared.js 의 buildCourses 결과. 다 보여 줬으면 버튼이 꺼진다
export function CourseSwipe({ courses }) {
  const [n, setN] = useState(1)
  return (
    <CardRow what="코스">
      {courses.slice(0, n).map((c, i) => (
        <CourseReceipt key={i} course={c} onOther={() => setN(n + 1)} noOther={n === courses.length} />
      ))}
    </CardRow>
  )
}

export function CourseReceipt({ course, title, onOther, noOther, savedId, onRemove, onPick }) {
  const pts = course.stops
  const { walks } = course // 미리 계산해 둔 실제 걷는 길 (pipeline/make_walks.py)
  const legs = pts.map((p, i) =>
    i === 0 ? null : walks[i - 1] ? toMin(walks[i - 1].m) : walkMin(pts[i - 1], p),
  )
  const total = legs.reduce((a, b) => a + (b || 0), 0)
  return (
    <div className="rcpt">
      <div className="course">
        <b className="hd">{title || (pts[0].t === 'start' ? `${pts[0].n}에서 출발하는 코스` : `${course.nopo.name}에서 시작하는 코스`)}</b>
        <CourseMap stops={pts} walks={walks} />
        <div className="th">
          <span>코스</span>
          <span>도보</span>
        </div>
        <ol>
          {pts.map((p, i) => (
            <li key={p.n + i}>
              <span className={`pin p-${p.t}`}>{i + 1}</span>
              <b>{onPick && p.nopo ? <button type="button" className="nmb" onClick={() => onPick(p.nopo)}>{p.n}</button> : p.n}</b>
              <span className="leg">{legs[i] == null ? '출발' : `${walks[i - 1] ? '' : '약 '}${legs[i]}분`}</span>
              {p.t !== 'start' && <small>{p.c}</small>}
            </li>
          ))}
        </ol>
        <div className="sum">
          <span>총 도보 시간</span>
          <b>약 {total}분</b>
        </div>
        <a className="kmap" href={naverWalk(pts)} target="_blank" rel="noopener noreferrer">
          네이버 지도에서 이 경로 보기 ›
        </a>
        {course.key && (
          <div className={`act${onOther ? '' : ' one'}`}>
            {onOther && (
              <button type="button" disabled={noOther} onClick={onOther}>
                다른 코스
              </button>
            )}
            <SaveCourse course={course} id={savedId} onRemove={onRemove} />
          </div>
        )}
        {/* 길 데이터 사용 조건(ODbL)이라 지우면 안 된다 */}
        <a className="osm" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
          길·장소 정보 © OpenStreetMap contributors · 한국관광공사
        </a>
      </div>
    </div>
  )
}
