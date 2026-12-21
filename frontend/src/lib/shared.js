// 여러 화면이 같이 쓰는 것: 브라우저 저장, 거리 계산, 노포 목록 불러오기.
// 거리 계산은 1차 시연 프로토타입과 같다: 말한 출발지가 없으면 노포가 있는 동네에서 가장 가까운 랜드마크에서 잰다.
import { useEffect, useState } from 'react'
import SPOTS from '../mocks/spots.json'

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

// 새로고침해도 남는 화면 상태. 탭을 닫으면 지워져서, QR로 새로 들어오면 홈부터 보인다
export function useKept(key, init) {
  const [value, setValue] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('nopo_' + key)) ?? init
    } catch {
      return init
    }
  })
  const keep = (v) => {
    setValue(v)
    try {
      sessionStorage.setItem('nopo_' + key, JSON.stringify(v))
    } catch {
      // 저장을 막아 둔 브라우저: 새로고침하면 홈으로 갈 뿐이다
    }
  }
  return [value, keep]
}

export function forget(...keys) {
  try {
    keys.forEach((k) => sessionStorage.removeItem('nopo_' + k))
  } catch {
    // 저장을 막아 둔 브라우저에는 지울 것도 없다
  }
}

export async function getJson(url, ms) {
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), ms)
  try {
    const res = await fetch(url, { signal: ctl.signal })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    return await res.json()
  } finally {
    clearTimeout(timer)
  }
}

// 챗봇에 함께 보내는 대전 16일 예보 { 날짜: { code, hi, lo, pop } }. 앱을 열고 한 번만 받는다. 못 받으면 null (서버가 계절로 짐작)
let forecast
export function getForecast() {
  forecast ??= getJson(
    'https://api.open-meteo.com/v1/forecast?latitude=36.35&longitude=127.38&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=16&timezone=Asia%2FSeoul',
    3000,
  )
    .then(({ daily: d }) =>
      Object.fromEntries(
        d.time
          .map((t, i) => [t, d.weather_code[i], d.temperature_2m_max[i], d.temperature_2m_min[i], d.precipitation_probability_max[i]])
          .filter(([, code, hi, lo]) => code != null && hi != null && lo != null) // 먼 날짜는 빈칸일 때가 있다
          .map(([t, code, hi, lo, pop]) => [t, { code, hi: Math.round(hi), lo: Math.round(lo), pop: pop ?? 0 }]),
      ),
    )
    .catch(() => {
      forecast = undefined // 다음 말에 다시 받아 본다
      return null
    })
  return forecast
}

// 지도 바탕: Leaflet + OpenStreetMap (키 없이 쓸 수 있고 한글 지명이 나온다).
// 색이 많아 어수선해서 index.css 에서 바탕 지도만 흐린 회색으로 눌러 노포 점이 잘 보이게 한다.
// 카카오맵 키가 생기면 카카오맵으로 바꾼다 (CLAUDE.md 기술 스택)
export const TILE = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const ATTR = '&copy; OpenStreetMap contributors'

// 네이버 지도 걷는 길찾기 주소 (출발/도착/경유). 한 곳만 주면 도착지만 채우고 출발지는 비워 둔다
// shortcut: 네이버가 공식으로 안내하는 주소 형식이 아니다, 링크가 안 열리면 여기만 고친다
export function naverWalk(stops) {
  const at = (p) => `${p.lng},${p.lat},${encodeURIComponent(p.n.replace(/[,/:]/g, ' '))},,`
  const from = stops.length > 1 ? at(stops[0]) : '-'
  const via = stops.slice(1, -1).map(at).join(':') || '-'
  return `https://map.naver.com/p/directions/${from}/${at(stops.at(-1))}/${via}/walk`
}

// 카카오맵 걷는 길찾기 주소 (출발 → 경유 → 도착 순서). 폰에서는 카카오맵 앱이나 모바일 지도로 열린다
// 이름 안의 , / 는 주소 구분자라 빈칸으로 바꾼다
export function kakaoWalk(stops) {
  const at = (p) => `${encodeURIComponent(p.n.replace(/[,/]/g, ' '))},${p.lat},${p.lng}`
  return `https://map.kakao.com/link/by/walk/${stops.map(at).join('/')}`
}

// 캐릭터: 달수 (12/16 새 그림). 앱에 나오는 기본 달수는 모두 여기서 가져간다
export const avatar = (small = true) => `/img/dalsu${small ? '_s' : ''}.webp`

// 기준 장소 38곳. 순서를 바꾸거나 더하면 pipeline/make_walks.py 를 다시 돌린다. key가 있는 3곳은 DB에 걷는 시간이 있다
export const LMS = [
  { key: 'sungsimdang', name: '성심당', lat: 36.32774, lng: 127.42725 },
  { key: 'daejeon_station', name: '대전역', lat: 36.3318, lng: 127.4336 }, // 역 앞 서광장 (철로 위에서 재면 역 안을 돌아 나온다)
  { key: 'ballpark', name: '볼파크', lat: 36.31616, lng: 127.43154 },
  { name: '중앙시장', lat: 36.32955, lng: 127.4332 },
  { name: '서대전역', lat: 36.3226, lng: 127.4038 },
  { name: '대전시청', lat: 36.3504, lng: 127.3848 },
  { name: '유성온천역', lat: 36.3538, lng: 127.3417 },
  { name: '충남대', lat: 36.3663, lng: 127.3448 },
  { name: '대전복합터미널', lat: 36.3504, lng: 127.4366 },
  { name: '한남대', lat: 36.3543, lng: 127.4211 },
  { name: '신탄진역', lat: 36.4508, lng: 127.4296 },
  { name: '도마시장', lat: 36.3125, lng: 127.3797 },
  { name: '판암역', lat: 36.3168, lng: 127.4598 },
  // 지하철 1호선 나머지 역 (위치 © OpenStreetMap contributors)
  { name: '신흥역', lat: 36.31958, lng: 127.44896 },
  { name: '대동역', lat: 36.32941, lng: 127.44291 },
  { name: '중앙로역', lat: 36.32859, lng: 127.42592 },
  { name: '중구청역', lat: 36.32478, lng: 127.41958 },
  { name: '서대전네거리역', lat: 36.32239, lng: 127.41251 },
  { name: '오룡역', lat: 36.3284, lng: 127.40506 },
  { name: '용문역', lat: 36.3382, lng: 127.39326 },
  { name: '탄방역', lat: 36.34595, lng: 127.38467 },
  { name: '시청역', lat: 36.35144, lng: 127.38659 },
  { name: '정부청사역', lat: 36.35761, lng: 127.38162 },
  { name: '갈마역', lat: 36.35766, lng: 127.37279 },
  { name: '월평역', lat: 36.35834, lng: 127.36446 },
  { name: '갑천역', lat: 36.35455, lng: 127.35456 },
  { name: '구암역', lat: 36.35663, lng: 127.33073 },
  { name: '현충원역', lat: 36.35941, lng: 127.32149 },
  { name: '월드컵경기장역', lat: 36.36683, lng: 127.3179 },
  { name: '노은역', lat: 36.37411, lng: 127.31791 },
  { name: '지족역', lat: 36.38411, lng: 127.31954 },
  { name: '반석역', lat: 36.39194, lng: 127.31482 },
  // 지하철이 안 닿는 동네를 채우는 학교·병원
  { name: '대덕대', lat: 36.39131, lng: 127.36556 },
  { name: '건양대병원', lat: 36.30671, lng: 127.34263 },
  { name: '대전과기대', lat: 36.30247, lng: 127.3748 },
  { name: '대전보건대', lat: 36.34961, lng: 127.45528 },
  { name: '배재대', lat: 36.32254, lng: 127.36789 },
  { name: '한밭대', lat: 36.35097, lng: 127.29853 },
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

// 미리 계산해 둔 실제 걷는 길 (pipeline/make_walks.py). 커서 따로 받고, 없으면 직선거리로 어림잡는다
let walks = null
const walksReady = import('../mocks/walks.json').then((m) => (walks = m.default)).catch(() => {})

// 걷는 속도: 분당 80m (기획서·서버와 같은 값)
export const toMin = (m) => Math.max(1, Math.round(m / 80))

// 노포까지 거리: { from, m, min }
export function distFrom(n, origin) {
  const real = walks?.lm[n.id]
  if (real) {
    const i = origin ? LMS.findIndex((l) => l.key && l.key === origin.key) : real.indexOf(Math.min(...real.filter((m) => m != null)))
    if (real[i] != null) return { from: LMS[i].name, m: Math.max(50, Math.round(real[i] / 50) * 50), min: toMin(real[i]) }
  }
  const o = origin || nearestLm(n.lat, n.lng)
  const m = Math.max(50, Math.round((hav(o.lat, o.lng, n.lat, n.lng) * 1.3) / 50) * 50)
  const min = o.key && n.walk_min?.[o.key] != null ? n.walk_min[o.key] : toMin(m)
  return { from: o.name, m, min }
}

export function fmtDist(d) {
  if (d.min > 30) return `${d.from}에서 약 ${(d.m / 1000).toFixed(1)}km` // 걸어서 30분이 넘으면 거리만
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
      .then((list) => walksReady.then(() => list))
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
// 코스 AI와 /api/course 가 생기기 전까지 들를 곳은 mocks/spots.json(실제 명소)에서 고른다.
export const walkMin = (a, b) => toMin(hav(a.lat, a.lng, b.lat, b.lng) * 1.3)

// walks.json 의 길(첫 점 + 차이, 10만분의 1도) → [[위도, 경도], …]
export function decodePath(p, reverse = false) {
  const out = []
  let lat = 0
  let lng = 0
  for (let i = 0; i < p.length; i += 2) {
    lat += p[i]
    lng += p[i + 1]
    out.push([lat / 1e5, lng / 1e5])
  }
  return reverse ? out.reverse() : out
}

// 노포 근처 10분(없으면 15분) 안의 장소를 가까운 순으로 2곳씩.
// walks: 들르는 곳 사이 구간마다 { m, path }, 계산해 둔 길이 없으면 null (직선으로 그린다)
// names: 저장한 코스를 다시 그릴 때 들를 곳 이름 (가까운 순 대신 그대로 쓴다)
export function buildCourse(nopo, off = 0, start = null, names = null) {
  // 노포나 출발지와 같은 곳은 뺀다 (성심당 ↔ 성심당 본점, 중앙시장 ↔ 대전 중앙시장)
  const same = (a, b) => a.includes(b) || b.includes(a)
  if (start && (same(start.name, nopo.name) || distFrom(nopo, start).min > 30)) start = null
  const real = walks?.near[nopo.id]
  const all = real
    ? real.map(([i, m, p]) => ({ ...SPOTS[i], i, min: toMin(m), leg: { m, path: decodePath(p, true) } }))
    : SPOTS.map((s, i) => ({ ...s, i, min: walkMin(nopo, s), leg: null }))
  const withMin = all.filter((s) => !same(s.n, nopo.name) && !(start && same(s.n, start.name)))
  let near = withMin.filter((s) => s.min <= 10)
  if (near.length < 2) near = withMin.filter((s) => s.min <= 15)
  near.sort((a, b) => a.min - b.min)
  const pick = names ? names.map((n) => all.find((s) => s.n === n)).filter(Boolean) : near.slice(off, off + 2)
  const stops = []
  const legs = []
  if (start) {
    stops.push({ n: start.name, c: '출발', t: 'start', lat: start.lat, lng: start.lng })
    const p = walks?.start[nopo.id]?.[start.key]
    legs.push(p ? { m: walks.lm[nopo.id][LMS.findIndex((l) => l.key === start.key)], path: decodePath(p) } : null)
  }
  stops.push({
    n: nopo.name,
    c: `노포 · ${nopo.menu || nopo.category}`,
    t: 'nopo',
    nopo,
    lat: nopo.lat,
    lng: nopo.lng,
  })
  if (pick[0]) legs.push(pick[0].leg)
  if (pick[1]) {
    const [a, b] = [pick[0].i, pick[1].i]
    const w = walks?.between[`${Math.min(a, b)}-${Math.max(a, b)}`]
    legs.push(w ? { m: w[0], path: decodePath(w[1], a > b) } : null)
  }
  // key: 저장할 때 보내는 값. 출발지가 세 기준점이 아니면(손님이 말한 곳) 저장하지 않는다
  const key = { nopo_id: nopo.id, spots: pick.map((s) => s.n), start: (start && LMK[start.key] && start.key) || '' }
  return { nopo, key, stops: [...stops, ...pick], walks: legs, more: near.length > off + 2, spots: pick.length }
}

// 한 노포로 볼 수 있는 코스들: 첫 코스 + "다른 코스" 3번까지. 근처에 갈 곳이 모자라면 그만큼 적다
const MAX_COURSE = 4
export function buildCourses(nopo, start = null) {
  const out = [buildCourse(nopo, 0, start)]
  while (out.length < MAX_COURSE && out.at(-1).more) out.push(buildCourse(nopo, out.length * 2, start))
  return out
}
