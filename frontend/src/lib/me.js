// 로그인한 사용자(마이페이지)와 찜: 화면 어디서나 쓰도록 Context로 나눈다.
// API는 docs/api.md "마이페이지". 로그인은 쿠키(nopo_uid)라 fetch에 따로 붙일 것이 없다.
import { createContext, useContext, useEffect, useState } from 'react'

export async function api(path, { method = 'GET', body, form } = {}) {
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

// { me, setMe, toggleFav(nopo), recordHistory(asked, ids), needLogin() }
export const MeContext = createContext({ me: null })
export const useMe = () => useContext(MeContext)

// 하트 옆 숫자: 같은 노포는 한 번만 묻고, 찜을 누르면 바뀐 숫자로 고친다
const likeCache = new Map()
const listeners = new Set()

export function setLike(id, value) {
  likeCache.set(id, value)
  listeners.forEach((f) => f())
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
