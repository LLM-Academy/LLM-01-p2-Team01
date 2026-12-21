// 시간 계산 (기획서 5-2 ④ "경기 시간 계산"). AI를 쓰지 않고 규칙으로만 계산한다.
// 실제 웨이팅 자료가 없어 업종·유명도·시간대로 어림잡은 값이다. 화면에도 "추정"이라고 적는다.
import { LMK, hav, toMin as walkMinutes } from './shared.js'

// 업종별 식사 시간(분)
export const EAT = { '밥·국': 25, 면: 20, 분식: 20, 중식: 30, 고기: 60, 해산물: 50, 주점: 90, 제과: 10 }
export const eatMin = (nopo) => EAT[nopo.category] || 30

// 분 → "17:40"
export const hm = (m) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`
export const nowMin = () => {
  const d = new Date()
  return d.getHours() * 60 + d.getMinutes()
}

// 붐비는 시간: 11:30~13:10, 17:30~19:30
const isPeak = (m) => (m >= 690 && m < 790) || (m >= 1050 && m < 1170)

// 대기 시간(분): 백년가게·대전명물·50년 이상·모범음식점 중 몇 개인지로 5~25분, 붐비지 않으면 절반
export function waitEst(nopo, at) {
  const tags = nopo.tags || []
  const pop =
    (nopo.is_baekyeon || tags.includes('백년가게') ? 1 : 0) +
    (tags.includes('대전명물') ? 1 : 0) +
    (nopo.years >= 50 ? 1 : 0) +
    (nopo.hygiene === '모범음식점' ? 1 : 0)
  const w = [5, 10, 15, 20, 25][Math.min(pop, 4)]
  return isPeak(at) ? w : Math.round(w / 2 / 5) * 5 || 0
}

const toMin = (h, m) => +h * 60 + +m

// "11:30~21:00 (준비시간 15:00~17:00)" → { open, close, breakFrom, breakTo } (분). 못 읽으면 null
export function parseHours(text) {
  const t = /(\d{1,2}):(\d{2})\s*~\s*(\d{1,2}):(\d{2})/.exec(text || '')
  if (!t) return null
  const b = /(?:준비\s*시간|브레이크|Break\s*Time)\s*(\d{1,2}):(\d{2})\s*~\s*(\d{1,2}):(\d{2})/i.exec(text)
  return {
    open: toMin(t[1], t[2]),
    close: toMin(t[3], t[4]),
    breakFrom: b ? toMin(b[1], b[2]) : null,
    breakTo: b ? toMin(b[3], b[4]) : null,
  }
}

// m(분) 시각에 영업 중인지: true / false / null(영업시간 정보 없음)
export function openAt(nopo, m) {
  const h = parseHours(nopo.open_hours)
  if (!h) return null
  return h.close > h.open ? m >= h.open && m < h.close : m >= h.open || m < h.close
}

// 지금 영업 상태: ['영업 중', true] 같은 [글자, 열었는지]. 정보가 없으면 null
export function openState(nopo) {
  const h = parseHours(nopo.open_hours)
  if (!h) return null
  const now = nowMin()
  const day = '일월화수목금토'[new Date().getDay()]
  const closed = nopo.closed_days || ''
  // "매주 월요일"처럼 매주 쉬는 요일만 본다. "첫째·셋째 월요일"은 오늘이 그날인지 알 수 없어 넘어간다
  if (!/매일|연중무휴|첫째|둘째|셋째|넷째|다섯째/.test(closed) && closed.includes(`${day}요일`)) return ['오늘 휴무', false]
  if (h.breakFrom != null && now >= h.breakFrom && now < h.breakTo) return ['준비 시간', false]
  return openAt(nopo, now) ? ['영업 중', true] : ['영업 전·종료', false]
}

// 볼파크까지 걷는 시간(분): DB 값이 있으면 그것, 없으면 직선거리로 어림
function ballparkWalk(nopo) {
  if (nopo.walk_min?.ballpark != null) return nopo.walk_min.ballpark
  const bp = LMK.ballpark
  return walkMinutes(hav(nopo.lat, nopo.lng, bp.lat, bp.lng) * 1.3)
}

// 경기 시각(game, 분)에 맞추려면 몇 시까지 들어가야 하는지
// 들어갈 시각 = 경기 − 여유 10분 − 볼파크까지 도보 − 식사 − 대기
export function timePlan(nopo, game) {
  const eat = eatMin(nopo)
  const walk = ballparkWalk(nopo)
  let by = game - 10 - walk - eat - 15
  let wait = waitEst(nopo, by)
  by = game - 10 - walk - eat - wait
  wait = waitEst(nopo, by)
  by = game - 10 - walk - eat - wait
  return { eat, wait, walk, by, open: openAt(nopo, by) }
}

// 손님 말에서 경기 시각 찾기: "6시 반 경기" → 18:30. 시간 없이 "경기·직관"만 말하면 평일 경기 시간 18:30
// 기차·버스 시각이 같이 나오면("경기 끝나고 9시 KTX") 그 숫자는 경기 시각이 아니다.
// 그때는 "6시 반 경기"처럼 경기 바로 앞에 붙은 시각만 쓰고, 없으면 null(앞에서 들은 경기 시각을 그대로 둔다)
const RIDE = /기차|열차|KTX|SRT|ITX|버스|비행기|공항/i
export function parseGame(text) {
  if (!/경기|야구|직관|시합/.test(text)) return null
  const g = RIDE.test(text)
    ? /(\d{1,2})\s*시\s*(반|(\d{1,2})\s*분)?\s*(?:에\s*)?(?:하는\s*)?(?:경기|야구|시합)/.exec(text)
    : /(\d{1,2})\s*시\s*(반|(\d{1,2})\s*분)?/.exec(text)
  if (RIDE.test(text) && !g) return null
  if (g) {
    let h = +g[1]
    if (h > 23) return null
    if (h < 12) h += 12
    return h * 60 + (g[2] === '반' ? 30 : +(g[3] || 0))
  }
  return /경기|직관/.test(text) ? 18 * 60 + 30 : null
}
