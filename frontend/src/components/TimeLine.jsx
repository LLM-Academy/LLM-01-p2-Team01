// "시간 계산": 경기 시각에 맞추려면 몇 시까지 들어가야 하는지 (기획서 5-2 ④ 경기 시간 계산).
// 채팅의 추천 카드에만 나온다.
import { hm, parseHours, timePlan } from '../lib/time.js'

export default function TimeLine({ nopo, game }) {
  const t = timePlan(nopo, game)
  if (t.open === false) {
    const h = parseHours(nopo.open_hours)
    return (
      <>
        <b className="err">경기 전엔 문 닫아유</b>{' '}
        <small>
          영업 {hm(h.open)}~{hm(h.close)}
        </small>
      </>
    )
  }
  return (
    <>
      <b className="tl-by">{hm(t.by)}까지 입장</b>
      <small>{hm(game)} 경기 기준 · 추정</small>
      <ul className="tl">
        <li>대기 <b>{t.wait}분</b></li>
        <li>식사 <b>{t.eat}분</b></li>
        <li>걷기 <b>{t.walk}분</b></li>
        <li>여유 <b>10분</b></li>
      </ul>
    </>
  )
}
