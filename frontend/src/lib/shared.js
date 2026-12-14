// 여러 화면이 같이 쓰는 것: 브라우저 저장, 거리 계산, 노포 목록 불러오기.
// 거리 계산은 1차 시연 프로토타입과 같다: 말한 출발지가 없으면 노포가 있는 동네에서 가장 가까운 랜드마크에서 잰다.
import { useEffect, useState } from 'react'

export function store(key, value) {
  if (value === undefined) {
    try {
      return JSON.parse(localStorage.getItem('nopo_' + key) || 'null')
    } catch {
      return null
    }
  }
  localStorage.setItem('nopo_' + key, JSON.stringify(value))
}

// 지도 바탕: Leaflet + OpenStreetMap (키 없이 쓸 수 있고 한글 지명이 나온다).
// 색이 많아 어수선해서 index.css 에서 바탕 지도만 흐린 회색으로 눌러 노포 점이 잘 보이게 한다.
// 카카오맵 키가 생기면 카카오맵으로 바꾼다 (CLAUDE.md 기술 스택)
export const TILE = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const ATTR = '&copy; OpenStreetMap contributors'

// 캐릭터: 프로토타입의 기본값(조개국자)
export const CHAR = 'chef2'
export const avatar = (small = true) => `/img/${CHAR}${small ? '_s' : ''}.png`

// 랜드마크 (프로토타입과 같은 13곳). key가 있는 3곳은 DB에 걷는 시간이 있다
export const LMS = [
  { key: 'sungsimdang', name: '성심당', lat: 36.32766, lng: 127.4273 },
  { key: 'daejeon_station', name: '대전역', lat: 36.3326, lng: 127.4342 },
  { key: 'ballpark', name: '볼파크', lat: 36.3168, lng: 127.429 },
  { name: '중앙시장', lat: 36.3305, lng: 127.4335 },
  { name: '서대전역', lat: 36.3226, lng: 127.4038 },
  { name: '대전시청', lat: 36.3504, lng: 127.3848 },
  { name: '유성온천역', lat: 36.3538, lng: 127.3417 },
  { name: '충남대', lat: 36.3663, lng: 127.3448 },
  { name: '대전복합터미널', lat: 36.3504, lng: 127.4366 },
  { name: '한남대', lat: 36.3543, lng: 127.4211 },
  { name: '신탄진역', lat: 36.4508, lng: 127.4296 },
  { name: '도마시장', lat: 36.3125, lng: 127.3797 },
  { name: '판암역', lat: 36.3168, lng: 127.4598 },
]
export const LMK = Object.fromEntries(LMS.filter((l) => l.key).map((l) => [l.key, l]))

export function hav(a, b, c, d) {
  const R = 6371000
  const t = Math.PI / 180
  const x = Math.sin(((c - a) * t) / 2) ** 2 + Math.cos(a * t) * Math.cos(c * t) * Math.sin(((d - b) * t) / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(x))
}

export function nearestLm(lat, lng) {
  return LMS.reduce((best, l) => {
    const d = hav(lat, lng, l.lat, l.lng)
    return d < best.d ? { l, d } : best
  }, { l: null, d: 1e12 }).l
}

// 노포까지 거리: { from, m, min }
export function distFrom(n, origin) {
  const o = origin || nearestLm(n.lat, n.lng)
  const m = Math.max(50, Math.round((hav(o.lat, o.lng, n.lat, n.lng) * 1.3) / 50) * 50)
  const min = o.key && n.walk_min?.[o.key] != null ? n.walk_min[o.key] : Math.max(1, Math.round(m / 70))
  return { from: o.name, m, min }
}

export function fmtDist(d) {
  if (d.min > 30) return `${d.from}에서 약 ${(d.m / 1000).toFixed(1)}km, 도보 이동 어려움`
  return `${d.from}에서 약 ${d.m >= 1000 ? (d.m / 1000).toFixed(1) + 'km' : d.m + 'm'}, 도보 ${d.min}분`
}

// 노포 434곳: 처음 한 번만 불러와 같이 쓴다
let nopoPromise = null
export function loadNopo() {
  if (!nopoPromise) {
    nopoPromise = fetch('/api/nopo')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .catch((e) => {
        nopoPromise = null
        throw e
      })
  }
  return nopoPromise
}

export function useNopo() {
  const [list, setList] = useState(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    let alive = true
    loadNopo()
      .then((l) => alive && setList(l))
      .catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [])
  return { list, error }
}

// ── 도보 코스 (기획서 5-2 ⑤) ──
// 코스 AI와 /api/course 가 생기기 전까지 카페·놀거리는 아래 예시 장소에서 고른다 (1차 시연 프로토타입과 같음).
const SPOTS = [
  { n: '성심당 본점', t: 'cafe', c: '빵집', lat: 36.32766, lng: 127.4273 },
  { n: '으능정이 문화의거리', t: 'play', c: '거리 구경', lat: 36.329, lng: 127.4279 },
  { n: '대흥동 골목 찻집', t: 'cafe', c: '카페', lat: 36.3256, lng: 127.4247 },
  { n: '대전근현대사전시관 (옛 충남도청)', t: 'play', c: '전시', lat: 36.3275, lng: 127.4205 },
  { n: '목척교·대전천 산책길', t: 'play', c: '산책', lat: 36.3293, lng: 127.4316 },
  { n: '테미오래', t: 'play', c: '전시·정원', lat: 36.3194, lng: 127.4229 },
  { n: '소제동 카페거리', t: 'cafe', c: '카페', lat: 36.3332, lng: 127.4401 },
  { n: '대전 중앙시장', t: 'play', c: '시장 구경', lat: 36.3305, lng: 127.4335 },
  { n: '보문산 숲길 입구', t: 'play', c: '산책', lat: 36.3125, lng: 127.4252 },
  { n: '유성온천 족욕체험장', t: 'play', c: '족욕', lat: 36.3546, lng: 127.3418 },
  { n: '한밭수목원', t: 'play', c: '산책', lat: 36.3687, lng: 127.388 },
  { n: '둔산동 카페거리', t: 'cafe', c: '카페', lat: 36.352, lng: 127.379 },
]

export const walkMin = (a, b) => Math.max(1, Math.round((hav(a.lat, a.lng, b.lat, b.lng) * 1.3) / 70))

// 노포 근처 10분(없으면 15분) 안의 장소를 가까운 순으로 2곳씩
export function buildCourse(nopo, off = 0, start = null) {
  const withMin = SPOTS.map((s) => ({ ...s, min: walkMin(nopo, s) }))
  let near = withMin.filter((s) => s.min <= 10)
  if (near.length < 2) near = withMin.filter((s) => s.min <= 15)
  near.sort((a, b) => a.min - b.min)
  const pick = near.slice(off, off + 2)
  const stops = []
  if (start && distFrom(nopo, start).min <= 30) stops.push({ n: start.name, c: '출발', t: 'start', lat: start.lat, lng: start.lng })
  stops.push({
    n: nopo.name,
    c: `노포 · ${nopo.menu || nopo.category} · 인허가 기준 ${nopo.years}년`,
    t: 'nopo',
    lat: nopo.lat,
    lng: nopo.lng,
  })
  return { nopo, stops: [...stops, ...pick], more: near.length > off + 2, spots: pick.length }
}
