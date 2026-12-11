// 마실(코스 메뉴): 인기 코스 + 저장한 코스 (기획서 MVP 코스 메뉴). 1차 시연 프로토타입과 같다.
// 인기 코스는 AI 없이 미리 정한 규칙으로 고른다. 저장한 코스는 로그인한 사용자만.
import { CourseReceipt } from '../components/Course.jsx'
import { LMK, buildCourse, useNopo } from '../lib/shared.js'

function nearest(list, key, ok) {
  return list
    .filter(ok)
    .sort((a, b) => (a.walk_min?.[key] ?? 99) - (b.walk_min?.[key] ?? 99) || b.years - a.years)[0]
}

export default function CoursePage({ needLogin }) {
  const { list, error } = useNopo()
  const popular = list
    ? [
        { t: '성심당에서 노포 한 끼', n: nearest(list, 'sungsimdang', (n) => n.tags.includes('백년가게') || n.tags.includes('대전명물')), start: LMK.sungsimdang },
        { t: '직관 전 노포 한 끼', n: nearest(list, 'ballpark', (n) => n.years >= 40), start: LMK.ballpark },
      ].filter((p) => p.n)
    : []

  return (
    <div className="pad">
      <p className="sec" style={{ padding: '0 0 8px' }}>
        인기 코스 <small>AI 없이 바로 보는 코스</small>
      </p>
      {!list && <p className="muted">{error ? '코스를 못 불러왔어유.' : '불러오는 중…'}</p>}
      {popular.map((p) => (
        <CourseReceipt key={p.t} course={buildCourse(p.n, 0, p.start)} title={p.t} />
      ))}
      <p className="sec" style={{ padding: '8px 0' }}>
        저장한 코스 <small>로그인 필요</small>
      </p>
      <p className="muted">
        코스를 저장하려면 로그인해 주세요.{' '}
        <button type="button" className="ghost" onClick={needLogin}>
          로그인
        </button>
      </p>
    </div>
  )
}
