// "시간 계산" 한 줄: 경기 시각에 맞추려면 몇 시까지 들어가야 하는지 (기획서 5-2 ④ 경기 시간 계산).
// 노포 카드와 상세 카드가 같이 쓴다. long 은 상세 카드용 긴 문구.
import { hm, parseHours, timePlan } from '../lib/time.js'

export default function TimeLine({ nopo, game, long = false }) {
  const t = timePlan(nopo, game)
  if (t.open === false) {
    const h = parseHours(nopo.open_hours)
    return (
      <>
        <b className="err">경기 전엔 문 닫아유</b>{' '}
        <small>
          영업 {hm(h.open)}~{hm(h.close)}
          {long ? ' · 다른 집을 골라 주셔유' : ''}
        </small>
      </>
    )
  }
  return (
    <>
      <b>{hm(t.by)}까지</b> 들어가면 {hm(game)} 경기 {long ? '전 도착' : 'OK'}
      {t.open == null && <small> (영업시간 정보 없음, 전화로 확인)</small>}
      <br />
      <small>
        대기 ~{t.wait}분 + 식사 ~{t.eat}분 + 볼파크까지 도보 {t.walk}분 + 여유 10분 (추정)
      </small>
    </>
  )
}
