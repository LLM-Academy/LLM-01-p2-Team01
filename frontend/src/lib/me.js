// 로그인한 사용자(마이페이지)와 찜: 화면 어디서나 쓰도록 Context로 나눈다.
// API는 docs/api.md "마이페이지". 로그인은 쿠키(nopo_uid)라 fetch에 따로 붙일 것이 없다.
import { createContext, useContext, useEffect, useState } from 'react'
import { LMK } from './shared.js'

// 마이페이지 "로그인 없이 미리 보기" 동안만 켜지는 예시 답 (pages/MyGuest.jsx). undefined 를 주면 서버에 묻는다
let demoApi = null
export const setDemoApi = (f) => {
  demoApi = f
}

export async function api(path, { method = 'GET', body, form } = {}) {
  const demo = demoApi?.(path, method)
  if (demo !== undefined) return demo
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: form || (body ? JSON.stringify(body) : undefined),
  })
  if (res.status === 401) throw Object.assign(new Error('로그인이 필요해유'), { status: 401 })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    const detail = typeof err.detail === 'string' ? err.detail : '잠깐 문제가 생겼어유'
    throw Object.assign(new Error(detail), { status: res.status })
  }
  return res.json()
}

export const PRIO = { distance: '가까운 곳', price: '싼 곳', likes: '찜 많은 곳' }

// { me, setMe, toggleFav(nopo), needLogin() }
// 추천 기록에 남기는 조건 한 줄: "대전역 · 국밥 · 20분 안 · 혼자". 서버가 알아들은 조건(정해진 낱말)만 쓰고 손님이 쓴 문장은 보내지 않는다.
// 출발지는 대전역·성심당·볼파크만: 다른 장소 이름은 저장하지 않는다
export function conditionLine(s) {
  const parts = [
    LMK[s.from?.key]?.name,
    s.area?.dong || s.area?.district,
    ...(s.menus || []),
    ...(s.categories || []),
    ...(s.tags || []),
    ...(s.moods || []),
    s.max_walk_min && `${s.max_walk_min}분 안`,
    s.with && { 부모: '가족·어른이랑', 친구: '친구·연인', 여럿: '여럿이' }[s.with] || s.with,
    s.min_years && `${s.min_years}년 넘은 집`,
  ]
  return parts.filter(Boolean).join(' · ').slice(0, 300) || '조건 없이 추천'
}

export const MeContext = createContext({ me: null })
export const useMe = () => useContext(MeContext)

// 하트 옆 숫자: 같은 노포는 한 번만 묻고, 찜을 누르면 바뀐 숫자로 고친다
const likeCache = new Map()
const listeners = new Set()

export function setLike(id, value) {
  likeCache.set(id, value)
  listeners.forEach((f) => f(id, value))
}

// 하트가 바뀔 때마다 fn(노포 id, { likes, saved })를 부른다. 돌려주는 함수를 부르면 그만 듣는다
export function onLike(fn) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function useLike(id) {
  const { me } = useMe()
  const [, rerender] = useState(0)
  useEffect(() => {
    const f = () => rerender((n) => n + 1)
    listeners.add(f)
    return () => listeners.delete(f)
  }, [])
  useEffect(() => {
    if (id == null) return
    api(`/likes?ids=${id}`)
      .then((d) => setLike(id, d[id] || { likes: 0, saved: false }))
      .catch(() => {})
  }, [id, me?.id])
  return likeCache.get(id) || { likes: 0, saved: false }
}

// 사진을 256px 정사각형 JPEG로 줄인다 (DB에는 300KB까지)
export function shrinkImage(file, size = 256) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => {
      const s = Math.min(img.width, img.height)
      const c = document.createElement('canvas')
      c.width = c.height = size
      c.getContext('2d').drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, size, size)
      URL.revokeObjectURL(img.src)
      c.toBlob((b) => (b ? resolve(b) : reject(new Error('사진을 줄이지 못했어유'))), 'image/jpeg', 0.85)
    }
    img.onerror = () => reject(new Error('사진 파일을 열 수 없어유'))
    img.src = URL.createObjectURL(file)
  })
}
