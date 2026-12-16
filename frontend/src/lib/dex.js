// 도감 사진: 카드를 발급받을 때 가게(외부) 사진과 메뉴 사진 두 장을 올린다.
// 로그인했으면 서버에 저장하고(uploadCard), 로그인 없이 미리 볼 때만 이 기기의 브라우저에 저장한다(saveDexPhoto).
// 브라우저 저장 공간이 작아서 사진은 긴 쪽 720px 의 JPEG 로 줄여서 넣는다.
import { useSyncExternalStore } from 'react'
import mock from '../mocks/book.json'
import { api } from './me.js'
import { store } from './shared.js'

export const KIND_LABEL = { out: '외부 사진', menu: '메뉴 사진' }

// 예시 카드의 테스트 사진(mocks/book.json) 위에, 이 기기에서 등록한 사진을 덮어쓴다
const sample = Object.fromEntries(mock.cards.filter((c) => c.photos).map((c) => [c.nopo_id, c.photos]))
let mine = store('dex_photos') || {} // 이 기기에서 등록한 사진 { 노포 id: { out, menu } }
const merge = () => {
  const all = { ...sample }
  for (const id of Object.keys(mine)) all[id] = { ...sample[id], ...mine[id] }
  return all
}
let photos = merge()
const listeners = new Set()
const subscribe = (fn) => {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

// 이 기기에 저장된 도감 사진. 사진이 바뀌면 이걸 쓰는 화면이 모두 다시 그려진다. 예시 사진은 미리 보기(demo)에서만 섞는다
export function useDexPhotos(demo) {
  return useSyncExternalStore(subscribe, () => (demo ? photos : mine))
}

// ── 대표 사진: 모든 사용자에게 보이는 사진 ──
// 로그인한 이용자들이 도감에 올린 사진 중 가장 최근 것. 서버가 노포 객체의 photos 칸({ out, menu })으로 준다.
// 노포지도 목록·노포 카드·상세 카드에 나온다.
export const repPhotos = (nopo) => nopo.photos || {}
// 목록에 작게 보여 줄 대표 사진: 외부 사진이 먼저, 없으면 메뉴 사진
export const repThumb = (nopo) => repPhotos(nopo).out || repPhotos(nopo).menu || null

async function shrink(file, max = 720) {
  const bmp = await createImageBitmap(file)
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height))
  const cv = document.createElement('canvas')
  cv.width = Math.round(bmp.width * k)
  cv.height = Math.round(bmp.height * k)
  cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  return cv
}

// 로그인한 사람의 카드 발급: 카드와 사진 두 장을 서버에 한 번에 저장한다. 돌려주는 값은 사진 주소 { out, menu }
export async function uploadCard(id, files) {
  const form = new FormData()
  for (const kind of ['out', 'menu']) {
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
  photos = merge()
  listeners.forEach((fn) => fn())
}

// ── 도감 책(모음) · 스페셜 달수 · 해금 ── (모두 규칙으로만 판정한다. AI 안 씀)
// 책 id 는 "menu:칼국수", "gu:중구" 처럼 "종류:이름"

// 책마다 주는 달수 옷(스킨). 그림은 나중에 새로 그릴 예정이라 지금은 있는 달수 그림을 임시로 쓴다
const BOOK_SKIN = {
  'menu:칼국수': 'chef1',
  'menu:찌개백반': 'chef3',
  'menu:짜장짬뽕': 'hot',
  'menu:백숙삼계탕': 'autumn',
  'menu:삼겹살': 'chef2',
  'gu:동구': 'spring',
  'gu:중구': 'cold',
  'gu:서구': 'freezing',
  'gu:유성구': 'chef2',
  'gu:대덕구': 'chef3',
  'title:백년가게': 'cold',
  'title:대전명물': 'chef1',
  'title:한우물': 'autumn',
  'title:착한가격': 'spring',
  'title:모범음식점': 'freezing',
}
// 목록에 없는 책은 기본 달수 그림을 쓴다
export const skinOf = (bookId) => BOOK_SKIN[bookId] || 'chef2'

// 해금 단계: 그 책에서 1곳·3곳·5곳을 모을 때마다 한 단계씩. 책이 작으면 전체 곳 수에 맞춘다
export function stagesOf(total) {
  return [...new Set([1, 3, 5].map((n) => Math.min(n, total)))].filter((n) => n > 0)
}
// 지금 몇 단계인지 (0 = 아직 하나도 못 모음). 마지막 단계에 닿으면 달수 옷이 열린다
export const stageOf = (have, total) => stagesOf(total).filter((n) => have >= n).length
export const skinUnlocked = (have, total) => total > 0 && stageOf(have, total) === stagesOf(total).length

// 스페셜 달수: 책마다 한 집. 아무 조건 없이 무작위로 한 번 뽑아 이 기기에 적어 둔다 { 책 id: 노포 id }
// 한 집이 여러 책의 스페셜로 몰리지 않게, 다른 책이 이미 뽑은 집은 빼고 뽑는다.
// (책의 노포가 전부 다른 책에 뽑혀 있을 때만 어쩔 수 없이 겹친다)
// 로그인·DB 가 붙으면 서버에서 뽑아 저장하는 것으로 바꾼다
export function specialsFor(books) {
  const saved = store('dex_special') || {}
  const result = {}
  const used = new Set()
  let changed = Object.keys(saved).some((id) => !books.some((b) => b.id === id)) // 없어진 책의 기록은 지운다
  for (const b of books) {
    const cur = saved[b.id]
    // 전에 뽑은 집을 그대로 쓴다. 다만 그 집이 책에서 빠졌거나 앞의 책과 겹치면 다시 뽑는다
    if (cur != null && b.ids.includes(cur) && !used.has(cur)) {
      result[b.id] = cur
      used.add(cur)
      continue
    }
    const free = b.ids.filter((id) => !used.has(id))
    const pool = free.length ? free : b.ids
    if (!pool.length) continue
    result[b.id] = pool[Math.floor(Math.random() * pool.length)]
    used.add(result[b.id])
    changed = true
  }
  if (changed) store('dex_special', result)
  return result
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
