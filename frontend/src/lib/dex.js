// 도감 사진: 같은 카드를 외부 사진과 메뉴 사진 두 가지로 모은다.
// 로그인과 사진 저장 API 가 생기기 전까지는 이 기기의 브라우저에만 저장한다 (다른 기기·다른 사람에게는 안 보인다).
// 브라우저 저장 공간이 작아서 사진은 긴 쪽 720px 의 JPEG 로 줄여서 넣는다.
// 나중에 서버에 저장하게 되면 이 파일의 saveDexPhoto 와 처음 불러오는 부분만 API 호출로 바꾸면 된다.
import { useSyncExternalStore } from 'react'
import mock from '../mocks/book.json'
import rep from '../mocks/rep_photos.json'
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

// 저장된 도감 사진 전체. 사진이 바뀌면 이걸 쓰는 화면이 모두 다시 그려진다
export function useDexPhotos() {
  return useSyncExternalStore(subscribe, () => photos)
}

// ── 대표 사진: 모든 사용자에게 보이는 사진 ──
// 이용자들이 도감에 올린 사진 중에서 팀이 좋은 사진을 골라 대표 사진으로 정한다.
// 서버가 노포 객체의 photos 칸({ out, menu })으로 내려 줄 예정이고(API 미정), 그 전까지는 예시(mocks/rep_photos.json)를 쓴다.
// 내가 도감에 올린 사진(useDexPhotos)은 내 도감에서만 보이고, 골목지도·상세 카드에는 대표 사진만 나온다.
export const repPhotos = (nopo) => nopo.photos || rep.photos[nopo.id] || {}
// 목록에 작게 보여 줄 대표 사진: 외부 사진이 먼저, 없으면 메뉴 사진
export const repThumb = (nopo) => repPhotos(nopo).out || repPhotos(nopo).menu || null

async function shrink(file, max = 720) {
  const bmp = await createImageBitmap(file)
  const k = Math.min(1, max / Math.max(bmp.width, bmp.height))
  const cv = document.createElement('canvas')
  cv.width = Math.round(bmp.width * k)
  cv.height = Math.round(bmp.height * k)
  cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  return cv.toDataURL('image/jpeg', 0.8)
}

// 사진 한 장 저장. 저장 공간이 꽉 찼거나 사진을 못 읽으면 오류를 던진다
export async function saveDexPhoto(id, kind, file) {
  const url = await shrink(file)
  const next = { ...mine, [id]: { ...mine[id], [kind]: url } }
  store('dex_photos', next)
  mine = next
  photos = merge()
  listeners.forEach((fn) => fn())
}
