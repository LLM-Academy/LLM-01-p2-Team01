// 코스: 인기 코스 + 저장한 코스 (기획서 MVP 코스 메뉴).
// 인기 코스는 팀이 미리 짠 코스(mocks/courses.json)이고 AI를 쓰지 않는다. 저장한 코스는 로그인한 사용자만.
// 코스에 든 노포의 이름·메뉴·업력은 /api/nopo 의 값(DB에 있는 사실)만 보여 준다.
import { useEffect, useState } from 'react'
import CardRow from '../components/CardRow.jsx'
import { CourseReceipt } from '../components/Course.jsx'
import data from '../mocks/courses.json'
import walkData from '../mocks/course_walks.json'
import { api, useMe } from '../lib/me.js'
import { LMK, buildCourse, decodePath, useNopo } from '../lib/shared.js'

const AREAS = [
  ['sungsimdang', '성심당 근처'],
  ['ballpark', '야구장 근처'],
]

// 미리 짠 코스 → 영수증(CourseReceipt)이 그리는 모양. 노포가 DB에 없으면 그 코스는 보여 주지 않는다
function toCourse(c, byId) {
  const stops = c.stops.map((s) => {
    if (s.type !== 'nopo') return { n: s.name, c: s.note, t: s.kind, lat: s.lat, lng: s.lng }
    const n = byId.get(s.id)
    return n && { n: n.name, c: `노포 · ${n.menu || n.category} · 인허가 기준 ${n.years}년`, t: 'nopo', lat: n.lat, lng: n.lng, nopo: n }
  })
  if (stops.some((s) => !s)) return null
  return { nopo: stops.find((s) => s.nopo).nopo, stops, walks: walkData.courses[c.id].map(([m, p]) => ({ m, path: decodePath(p) })) }
}

// 저장한 코스 (마이페이지에서도 쓴다): 서버에는 노포·들를 곳 이름·출발지만 있어서 여기서 다시 그린다
export function SavedCourses() {
  const { list: nopo } = useNopo()
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    api('/me/courses').then(setRows).catch(() => setFailed(true))
  }, [])
  if (failed) return <p className="muted">저장한 코스를 못 불러왔어유. 조금 있다 다시 와 봐유.</p>
  if (!rows || !nopo) return <p className="muted">불러오는 중…</p>
  const byId = new Map(nopo.map((n) => [n.id, n]))
  const list = rows.filter((r) => byId.has(r.nopo_id))
  if (!list.length) return <p className="muted">아직 저장한 코스가 없어유. 채팅이나 노포지도에서 코스를 만들고 "코스 저장"을 눌러 봐유.</p>
  return (
    <CardRow what="코스">
      {list.map((r) => (
        <CourseReceipt
          key={r.id}
          course={buildCourse(byId.get(r.nopo_id), 0, LMK[r.start] || null, r.spots)}
          savedId={r.id}
          onRemove={() => setRows((prev) => prev.filter((x) => x.id !== r.id))}
        />
      ))}
    </CardRow>
  )
}

export default function CoursePage({ needLogin }) {
  const { list, error } = useNopo()
  const { me } = useMe()
  const [view, setView] = useState('popular') // 'popular' 인기 코스 | 'saved' 저장한 코스
  const [area, setArea] = useState('sungsimdang') // 인기 코스를 어느 근처로 볼지
  const byId = new Map((list || []).map((n) => [n.id, n]))
  const popular = list
    ? data.courses
        .filter((c) => c.area === area)
        .map((c) => ({ ...c, course: toCourse(c, byId) }))
        .filter((c) => c.course)
    : []

  return (
    <div className="pad">
      <div className="seg">
        <button type="button" className={view === 'popular' ? 'on' : ''} onClick={() => setView('popular')}>
          인기 코스
        </button>
        <button type="button" className={view === 'saved' ? 'on' : ''} onClick={() => setView('saved')}>
          저장한 코스
        </button>
      </div>
      {view === 'popular' ? (
        <>
          <div className="fil" style={{ padding: '0 0 12px' }}>
            {AREAS.map(([k, label]) => (
              <button key={k} type="button" className={area === k ? 'on' : ''} onClick={() => setArea(k)}>
                {label}
              </button>
            ))}
          </div>
          {!list && <p className="muted">{error ? '코스를 못 불러왔어유.' : '불러오는 중…'}</p>}
          <CardRow key={area} what="코스">
            {popular.map((c) => (
              <CourseReceipt key={c.id} course={c.course} title={c.title} />
            ))}
          </CardRow>
        </>
      ) : me ? (
        <SavedCourses />
      ) : (
        <p className="muted">
          코스를 저장하려면 로그인해 주세요.{' '}
          <button type="button" className="ghost" onClick={needLogin}>
            로그인
          </button>
        </p>
      )}
    </div>
  )
}
