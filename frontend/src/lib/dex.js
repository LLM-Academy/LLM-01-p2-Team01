// 도감 사진: 카드를 발급받을 때 가게(외부) 사진이나 메뉴 사진을 올린다. 한 장만 있어도 된다.
// 로그인했으면 서버에 저장하고(uploadCard), 로그인 없이 미리 볼 때만 이 기기의 브라우저에 저장한다(saveDexPhoto).
// 브라우저 저장 공간이 작아서 사진은 긴 쪽 720px 의 JPEG 로 줄여서 넣는다.
import { useEffect, useState, useSyncExternalStore } from 'react'
import { api } from './me.js'
import { store } from './shared.js'

export const KIND_LABEL = { out: '외부 사진', menu: '메뉴 사진' }

// 이 기기에서 등록한 사진 { 노포 id: { out, menu } }. 예시 카드에는 사진이 없다 (이용자가 올린 사진만 보여 준다)
let mine = store('dex_photos') || {}
const listeners = new Set()
const subscribe = (fn) => {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

// 이 기기에 저장된 도감 사진. 사진이 바뀌면 이걸 쓰는 화면이 모두 다시 그려진다
export function useDexPhotos() {
  return useSyncExternalStore(subscribe, () => mine)
}

// ── 대표 사진: 모든 사용자에게 보이는 사진 ──
// 로그인한 이용자들이 도감에 올린 사진 중 가장 최근 것. 서버가 노포 객체의 photos 칸({ out, menu })으로 준다.
// 노포지도 목록·노포 카드에 나온다. 상세 카드는 아래 useNopoPhotos 로 올라온 사진을 모두 보여 준다.
export const repPhotos = (nopo) => nopo.photos || {}
// 목록에 작게 보여 줄 대표 사진: 외부 사진이 먼저, 없으면 메뉴 사진
export const repThumb = (nopo) => repPhotos(nopo).out || repPhotos(nopo).menu || null

// 상세 카드: 이용자들이 이 집에 올린 사진 모두 [{ kind, url }], 최근 것부터.
// 목록이 올 때까지(또는 못 받으면) 이미 알고 있는 가장 최근 사진을 먼저 보여 준다
export function useNopoPhotos(nopo) {
  const [all, setAll] = useState(null)
  useEffect(() => {
    let alive = true
    api(`/nopo/${nopo.id}/photos`)
      .then((l) => alive && setAll(l))
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [nopo.id])
  if (all) return all
  const time = (p) => Number(p.url.split('v=')[1]) // 올린 시각. 목록이 왔을 때 순서가 바뀌어 보이지 않게 최근 것부터 놓는다
  return ['out', 'menu'].filter((k) => repPhotos(nopo)[k]).map((k) => ({ kind: k, url: repPhotos(nopo)[k] })).sort((a, b) => time(b) - time(a))
}

async function shrink(file, max = 720) {
  const bmp = await createImageBitmap(file)
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height))
  const cv = document.createElement('canvas')
  cv.width = Math.round(bmp.width * k)
  cv.height = Math.round(bmp.height * k)
  cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  return cv
}

// 로그인한 사람의 카드 발급: 카드와 사진(한 장이나 두 장)을 서버에 한 번에 저장한다. 돌려주는 값은 올린 사진의 주소 { out, menu }
export async function uploadCard(id, files) {
  const form = new FormData()
  for (const kind of Object.keys(files)) {
    const cv = await shrink(files[kind]).catch(() => null)
    const blob = cv && (await new Promise((r) => cv.toBlob(r, 'image/jpeg', 0.8)))
    if (!blob) throw new Error('사진 파일을 열 수 없어유')
    form.append(kind, blob, `${kind}.jpg`)
  }
  return api(`/cards/${id}/photos`, { method: 'PUT', form })
}

// 사진 한 장 저장. 저장 공간이 꽉 찼거나 사진을 못 읽으면 오류를 던진다
export async function saveDexPhoto(id, kind, file) {
  const url = (await shrink(file)).toDataURL('image/jpeg', 0.8)
  const next = { ...mine, [id]: { ...mine[id], [kind]: url } }
  store('dex_photos', next)
  mine = next
  listeners.forEach((fn) => fn())
}

// 이 기기에 저장한 사진 지우기 (미리 보기에서 카드를 지울 때)
export function removeDexPhotos(id) {
  const next = { ...mine }
  delete next[id]
  store('dex_photos', next)
  mine = next
  listeners.forEach((fn) => fn())
}

// ── 도감 책(모음) · 스페셜 달수 · 해금 ── (모두 규칙으로만 판정한다. AI 안 씀)
// 책 id 는 "menu:칼국수", "gu:중구" 처럼 "종류:이름"

// 책마다 주는 달수 옷(스킨). 새 그림은 하나씩 들어오는 중이고(NEW_SKINS), 나머지는 예전 달수 그림을 임시로 쓴다
const BOOK_SKIN = {
  'menu:칼국수': 'noodle',
  'menu:찌개백반': 'baekban',
  'menu:짜장짬뽕': 'jungguk',
  'menu:백숙삼계탕': 'baeksuk',
  'menu:삼겹살': 'samgyeop',
  'gu:동구': 'station',
  'gu:중구': 'baseball',
  'gu:서구': 'shopping',
  'gu:유성구': 'onsen',
  'gu:대덕구': 'lab',
  'title:백년가게': 'pixel',
  'title:한우물': 'clay',
  'title:착한가격': 'knit',
  'title:모범음식점': 'jelly',
}
// 목록에 없는 책은 기본 달수 그림을 쓴다
export const skinOf = (bookId) => BOOK_SKIN[bookId] || 'chef2'
// 옷 그림 주소. 새로 받은 그림은 webp, 예전 임시 그림은 png
const NEW_SKINS = ['noodle', 'baekban', 'jungguk', 'baeksuk', 'samgyeop', 'baseball', 'station', 'onsen', 'lab', 'shopping', 'pixel', 'clay', 'knit', 'jelly']
export const skinImg = (name, small) => `/img/${name}${small ? '_s' : ''}.${NEW_SKINS.includes(name) ? 'webp' : 'png'}`

// 해금 단계: 그 책에서 1곳·3곳·5곳을 모을 때마다 한 단계씩. 책이 작으면 전체 곳 수에 맞춘다
export function stagesOf(total) {
  return [...new Set([1, 3, 5].map((n) => Math.min(n, total)))].filter((n) => n > 0)
}
// 지금 몇 단계인지 (0 = 아직 하나도 못 모음). 마지막 단계에 닿으면 달수 옷이 열린다
export const stageOf = (have, total) => stagesOf(total).filter((n) => have >= n).length
export const skinUnlocked = (have, total) => total > 0 && stageOf(have, total) === stagesOf(total).length

// 스페셜 달수: 책마다 한 집 { 책 id: 노포 id }. 다른 책이 이미 뽑은 집은 빼고 뽑아서 한 집이 여러 책에 몰리지 않는다.
// (책의 노포가 전부 다른 책에 뽑혀 있을 때만 어쩔 수 없이 겹친다)
// 로그인한 사람은 계정 번호(userId)로 뽑는다. 저장하지 않아도 같은 계정이면 휴대폰·컴퓨터 어디서나 같은 집이 나오고, 사람마다는 다르다.
// 로그인 전 미리 보기는 이 기기에서 만든 번호로 뽑는다.
export function specialsFor(books, userId) {
  let who = userId
  if (who == null) {
    who = store('dex_guest') || `guest-${Math.random()}`
    store('dex_guest', who)
  }
  const result = {}
  const used = new Set()
  for (const b of books) {
    const free = b.ids.filter((id) => !used.has(id))
    const pool = free.length ? free : b.ids
    if (!pool.length) continue
    // 집마다 점수를 매겨 가장 낮은 집을 고른다. 목록 순서가 바뀌거나 노포가 조금 늘고 줄어도 결과가 거의 그대로다
    const score = new Map(pool.map((id) => [id, hash(`${who}|${b.id}|${id}`)]))
    result[b.id] = pool.reduce((a, id) => (score.get(id) < score.get(a) || (score.get(id) === score.get(a) && id < a) ? id : a))
    used.add(result[b.id])
  }
  return result
}
// 글자를 고르게 흩어진 숫자로 바꾼다. 같은 글자면 언제나 같은 숫자가 나온다. 이 식을 바꾸면 모두의 스페셜 집이 바뀐다
function hash(text) {
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619)
  h = Math.imul(h ^ (h >>> 16), 2246822507)
  h = Math.imul(h ^ (h >>> 13), 3266489909)
  return (h ^ (h >>> 16)) >>> 0
}

// 입고 있는 달수 옷 (홈 화면 달수가 이 옷을 입는다). null 이면 날씨에 맞춘 기본 옷
let skin = store('dex_skin') || null
const skinListeners = new Set()
export function useSkin() {
  return useSyncExternalStore(
    (fn) => {
      skinListeners.add(fn)
      return () => skinListeners.delete(fn)
    },
    () => skin,
  )
}
export function wearSkin(next) {
  skin = next
  store('dex_skin', next)
  skinListeners.forEach((fn) => fn())
}
