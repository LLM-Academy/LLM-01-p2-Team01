// 도감: 찜한 노포·도감 카드 (기획서 MVP 저장, 후순위 도감).
// 로그인한 사용자만 쓴다 (CLAUDE.md). 소셜 로그인이 붙기 전까지는 로그인 안내가 보이고,
// "로그인 없이 미리 보기"를 누르면 예시 데이터(mocks/book.json)로 채운 화면을 볼 수 있다.
// 카드는 "+ 등록하기"에서 가게를 고르고 가게 사진이나 메뉴 사진을 올리면(한 장만 있어도 된다), 사진을 확인한 뒤 발급된다.
//   로그인했으면 서버의 AI 가 가게 사진·메뉴 사진이 맞는지 본다 (backend/app/agent/photo.py). 미리 보기에서는 확인하지 않는다.
// 카드 앞면은 달수, 뒷면은 올린 사진. 크게 보기에서 카드를 누르면 뒤집힌다.
// 책(메뉴·지역구 도감)마다 스페셜 달수가 무작위로 한 집에 숨어 있고, 책을 채워 갈수록 달수 옷이 열린다 (lib/dex.js).
// 로그인한 사람의 카드와 사진은 서버(/api/cards)에, 로그인 없이 미리 볼 때는 이 기기의 브라우저에만 저장된다.
import { useEffect, useRef, useState } from 'react'
import CatIcon from '../components/CatIcon.jsx'
import Ico from '../components/Ico.jsx'
import DexCard, { DexCardBack } from '../components/DexCard.jsx'
import { ReviewFields } from '../components/Review.jsx'
import mock from '../mocks/book.json'
import { api, useMe } from '../lib/me.js'
import { removeDexPhotos, skinImg, skinOf, saveDexPhoto, skinUnlocked, specialsFor, stageOf, stagesOf, uploadCard, useDexPhotos, useSkin, wearSkin } from '../lib/dex.js'
import { avatar, store, useKept, useNopo } from '../lib/shared.js'

// 업력 등급 (기획서 4-3 노포 도감). 한정판(모은 노포가 문을 닫았을 때)은 아직 해당 노포가 없어 모은 현황에서 뺐다
const TIERS = [
  ['일반', '30~39년'],
  ['희귀', '40~49년'],
  ['전설', '50년 넘음'],
]
// 메뉴 도감: 메뉴 태그 중 가게 수가 많은 순으로 5개 (12/14 DB 기준 칼국수 31 · 찌개백반 26 · 짜장짬뽕 23 · 백숙삼계탕 22 · 삼겹살 22)
// 아래는 DB 태그 이름이다. 화면에 보이는 이름은 BOOK_NAME 에서 바꾼다
const MENU_SETS = ['칼국수', '찌개백반', '짜장짬뽕', '백숙삼계탕', '삼겹살']
// 타이틀 도감: 인증·지정·특징으로 묶는다. 이름 → 그 책에 드는 노포인지
const TITLE_SETS = {
  백년가게: (n) => n.is_baekyeon || n.tags.includes('백년가게'),
  한우물: (n) => n.tags.includes('한우물'),
  착한가격: (n) => Boolean(n.good_price),
  모범음식점: (n) => n.hygiene === '모범음식점',
}
// 화면에 보여 줄 책 이름. 책에 드는 노포는 왼쪽의 DB 태그로 고르고, 이름만 바꿔 보여 준다
// (찌개백반 태그 → "백반", 짜장짬뽕 태그 → "중국집", 백숙삼계탕 태그 → "백숙"). 표지의 세로 제목은 가운뎃점을 뺀다
const BOOK_NAME = { 찌개백반: '백반', 짜장짬뽕: '중국집', 백숙삼계탕: '백숙' }
const bookName = (key) => BOOK_NAME[key] || key
const spineName = (key) => bookName(key).replace('·', '')
// 지역구 도감: 대전 5개 구
const GU_SETS = ['동구', '중구', '서구', '유성구', '대덕구']
// 책 표지 색 (책장에 꽂힌 순서대로 돌려 쓴다)
const BOOK_COLORS = ['#EBDDB2', '#C7D5DE', '#CBD8BF', '#E8C9A9', '#DDC8D6'] // 한지 물들인 색: 치자(노랑)·쪽(푸른빛)·쑥(풀빛)·감물(주황)·오미자(연보라)
// 메뉴 책 표지에 붙일 음식 그림 (CatIcon 의 업종 그림을 빌려 쓴다)
const MENU_ICON = { 칼국수: '면', 찌개백반: '밥·국', 짜장짬뽕: '중식', 백숙삼계탕: '밥·국', 삼겹살: '고기' }

// 책 한 권 그림 (직접 그린 SVG): 한지를 실로 엮은 옛 책. 오른쪽을 다섯 구멍으로 꿰매고(오침 제본),
// 왼쪽 위에 세로 제목 띠를 붙였다. 표지 색은 --bc
// emblem: 그림 붙이는 동그란 한지를 그릴지 (지역구 책은 붙일 그림이 없어 그리지 않는다)
function BookArt({ emblem = true }) {
  const holes = [20, 50, 80, 110, 140]
  return (
    <svg className="art" viewBox="0 0 120 160" aria-hidden="true">
      {/* 아래에 겹친 속지 */}
      <g fill="#FBF6E6" stroke="#4A3524" strokeWidth="2">
        <rect x="11" y="11" width="104" height="146" rx="3" />
        <rect x="8.5" y="8.5" width="104" height="146" rx="3" />
      </g>
      {/* 한지 표지 */}
      <rect x="6" y="6" width="104" height="146" rx="3" fill="var(--bc)" stroke="#4A3524" strokeWidth="3" />
      {/* 한지 결: 닥나무 섬유가 비치는 느낌 */}
      <g fill="none" strokeLinecap="round" strokeWidth="1.2">
        <path d="M14 30q8-4 15 1M52 22q9 3 17-2M30 122q7-5 16 0M58 138q8-3 14 2M20 76q5 5 12 2M60 96q6-4 13 0M76 28q5 4 10 1M40 60q6-3 11 1M66 118q-5-4-11-1M24 146q6-2 10 2" stroke="#fff" opacity=".55" />
        <path d="M18 54q6 3 11-1M56 44q7-3 12 1M34 100q-5 3-10 0M70 76q5 3 9-1M46 144q5-3 9 0M62 62q4 4 9 2" stroke="#4A3524" opacity=".13" />
      </g>
      {/* 꿰맨 실: 책등 따라 세로줄, 구멍마다 가로로 감은 실 */}
      <g stroke="#B5362B" strokeWidth="2.6" strokeLinecap="round" fill="none">
        <path d="M97 7.5v143" />
        {holes.map((y) => (
          <path key={y} d={`M97 ${y}h12`} />
        ))}
        <path d="M97 20L109 7.5M97 140l12 11.5" />
      </g>
      {holes.map((y) => (
        <circle key={y} cx="97" cy={y} r="2.4" fill="#4A3524" />
      ))}
      {/* 그림 붙이는 동그란 한지 */}
      {emblem && <circle cx="73" cy="60" r="19" fill="#FFFDF6" stroke="#4A3524" strokeWidth="2.4" />}
      {/* 낙관(붉은 도장) */}
      <g transform="rotate(-6 80 130)">
        <rect x="70" y="120" width="20" height="20" rx="2.5" fill="#C2392D" />
        <path d="M74.5 125h11M74.5 130h11M74.5 135h11M80 124v12" stroke="#FFFDF6" strokeWidth="1.6" strokeLinecap="round" />
      </g>
    </svg>
  )
}
// 표지 딱지에 들어갈 음식 그림. 메뉴 책에만 있다 (지역구 책은 제목과 같은 글자를 또 넣게 돼서 뺐다)
function BookEmblem({ kindKey, name }) {
  return kindKey === 'menu' ? <CatIcon cat={MENU_ICON[name]} className="em" /> : null
}

// 도감 모음의 종류: 이름과, 어떤 노포가 그 모음에 들어가는지
const SET_KINDS = {
  menu: { label: '메뉴 도감', keys: MENU_SETS, has: (n, key) => n.tags.includes(key) },
  gu: { label: '지역구 도감', keys: GU_SETS, has: (n, key) => n.district === key },
  title: { label: '타이틀 도감', keys: Object.keys(TITLE_SETS), has: (n, key) => TITLE_SETS[key](n) },
}
// 카드를 발급받으려면 둘 중 하나는 올려야 한다
const KINDS = [
  ['out', '가게 사진'],
  ['menu', '메뉴 사진'],
]

// 카드 발급 화면: 가게 고르기 → 가게 사진·메뉴 사진 올리기 → 달수가 확인 → 카드 발급
// 후기는 여기에서만 쓴다. 별점과 글을 둘 다 써야 카드를 받는다
// onDone(nopo, files) 는 발급 결과 { special, skins } 를 주거나, 저장에 실패하면 null
function Register({ me, list, favorites, got, first, toast, onDone, onClose }) {
  const [nopo, setNopo] = useState(first || null)
  const [q, setQ] = useState('')
  const [files, setFiles] = useState({}) // { out: File, menu: File }
  const [views, setViews] = useState({}) // 고른 사진 미리 보기 주소
  const [step, setStep] = useState('form') // 'form' 사진 넣기 | 'check' 달수가 확인 중 | 'done' 발급 완료
  const [result, setResult] = useState(null) // 발급 결과 { special, skins }
  const [stars, setStars] = useState(0) // 후기 별점. 0 이면 아직 안 누른 것
  const [body, setBody] = useState('') // 후기 글
  const [unsaved, setUnsaved] = useState(false) // 카드는 나왔는데 후기 저장만 실패했는지
  // 사진 넣기: 안드로이드는 카메라·갤러리를 먼저 고른다. 아이폰은 자기 메뉴(보관함·찍기·파일)가 늘 떠서 바로 열고, 컴퓨터는 파일 창을 연다
  const [ask, setAsk] = useState(null) // 카메라·갤러리를 고르는 중인 사진 칸 ('out' | 'menu'). null 이면 닫힘
  const cameraRef = useRef(null)
  const galleryRef = useRef(null)
  const kindRef = useRef('out') // 지금 고르는 사진이 들어갈 칸

  // 화면을 닫을 때 미리 보기 주소를 정리한다
  const viewsRef = useRef(views)
  useEffect(() => {
    viewsRef.current = views
  }, [views])
  useEffect(() => () => Object.values(viewsRef.current).forEach((u) => URL.revokeObjectURL(u)), [])

  // 가게를 바꾸면 후기 칸을 비운다. 이미 카드가 있는 집(사진 다시 넣기)이면 전에 쓴 후기를 채워 둔다
  const nopoId = nopo?.id
  const again = Boolean(me && nopoId && got[nopoId])
  useEffect(() => {
    setStars(0)
    setBody('')
    if (!again) return
    let alive = true
    api(`/reviews/${nopoId}`)
      .then(({ mine }) => {
        if (!alive || !mine) return
        setStars(mine.stars)
        setBody(mine.body)
      })
      .catch(() => {})
    return () => {
      alive = false
    }
    // 카드를 받는 순간 again 이 바뀌어도 쓴 후기를 지우지 않게, 가게가 바뀔 때만 한다
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nopoId])

  const [drop, setDrop] = useState(false) // 드롭다운이 열려 있는지
  const word = q.trim()
  // 드롭다운 목록: 글자를 쳤을 때만, 그 글자가 이름에 들어간 집만. 찜한 집이 먼저, 그다음 가나다순.
  // 이미 카드가 있는 집은 고를 수 없게 맨 아래에 흐리게 "카드 있음"으로 둔다
  const favIds = new Set(favorites.map((n) => n.id))
  const options = word
    ? list
        .filter((n) => n.name.includes(word))
        .sort((x, y) => !!got[x.id] - !!got[y.id] || favIds.has(y.id) - favIds.has(x.id) || x.name.localeCompare(y.name, 'ko'))
    : []

  function startPick(kind) {
    kindRef.current = kind
    const ios = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1) // 아이패드는 맥이라고 한다
    if (!ios && window.matchMedia('(pointer: coarse)').matches) setAsk(kind)
    else galleryRef.current?.click()
  }

  function pickFile(e) {
    const kind = kindRef.current
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (views[kind]) URL.revokeObjectURL(views[kind])
    setFiles((p) => ({ ...p, [kind]: file }))
    setViews((p) => ({ ...p, [kind]: URL.createObjectURL(file) }))
  }

  const ready = nopo && (files.out || files.menu)

  // 서버는 카드가 있는 집에만 후기를 받는다. 그래서 카드가 나온 다음에 저장한다
  async function saveReview() {
    try {
      await api(`/reviews/${nopo.id}`, { method: 'PUT', body: { stars, body } })
      setUnsaved(false)
      return true
    } catch {
      setUnsaved(true)
      return false
    }
  }

  async function submit() {
    if (!stars) return toast?.('별점을 눌러 줘유')
    if (!body.trim()) return toast?.('후기를 적어 줘유')
    setStep('check')
    // 서버의 사진 확인을 기다린다. 빨리 끝나도 화면이 번쩍이지 않게 잠깐은 보여 준다
    const [res] = await Promise.all([onDone(nopo, files), new Promise((r) => setTimeout(r, 1600))])
    if (!res) return setStep('form')
    if (me) await saveReview()
    setResult(res)
    setStep('done')
  }

  if (step !== 'form') {
    return (
      <div className="dxview">
        <div className="dxreg issue">
          {step === 'check' ? (
            <>
              <img className="chk" src={avatar(false)} alt="" />
              <h3>달수가 사진을 보고 있어유…</h3>
              <p className="muted">{me ? '올린 사진이 맞는지 확인하는 중이에유.' : '미리 보기라서 사진은 확인하지 않아유.'}</p>
              <span className="dots">
                <i />
                <i />
                <i />
              </span>
            </>
          ) : (
            <>
              <h3>{result.special ? '✦ 스페셜 달수가 나왔어유!' : me ? '맞네유! 카드 나왔어유' : '카드 나왔어유'}</h3>
              <div className="issued">
                <DexCard nopo={nopo} date={result.date} special={result.special} big />
              </div>
              {result.skins.map((k) => (
                <p key={k} className="unlock">
                  <Ico name="gift" /> <b>{bookName(k.split(':')[1])} 달수 옷</b>이 열렸어유. 달수 옷장에서 입혀 봐유.
                </p>
              ))}
              {unsaved && (
                <p className="unlock">
                  후기는 저장하지 못했어유.{' '}
                  <button type="button" className="retry" onClick={async () => toast?.((await saveReview()) ? '후기를 저장했어유' : '아직 저장이 안 돼유. 잠시 뒤 다시 눌러 줘유')}>
                    다시 저장하기
                  </button>
                </p>
              )}
              <div className="dxact">
                <button type="button" className="go" style={{ gridColumn: '1 / -1' }} onClick={onClose}>
                  도감에 넣기
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    )
  }

  return (
    <div
      className="dxview"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="dxreg">
        <h3>도감 카드 받기</h3>
        <p className="muted">다녀온 노포를 고르고 가게 사진이나 메뉴 사진을 올려 주셔유.{me && ' 달수가 확인하고 카드를 줘유.'}</p>

        <b className="lb">1. 어느 집이에유?</b>
        {nopo ? (
          <div className="sel">
            <span>
              <b>{nopo.name}</b>
              <small>
                {nopo.district} {nopo.dong} · {nopo.tier}
              </small>
            </span>
            <button type="button" onClick={() => setNopo(null)}>
              바꾸기
            </button>
          </div>
        ) : (
          <div className="combo">
            <input
              className="find"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setDrop(true)
              }}
              onFocus={() => setDrop(true)}
              onKeyDown={(e) => e.key === 'Escape' && setDrop(false)}
              onBlur={() => setTimeout(() => setDrop(false), 150)}
              placeholder="가게 이름으로 찾기"
              autoComplete="off"
              role="combobox"
              aria-expanded={drop && Boolean(word)}
              aria-controls="dex-nopo-list"
            />
            {/* 등록 창 크기는 그대로 두고, 목록만 입력창 아래에 겹쳐서 뜬다 */}
            {drop && word && (
              <ul className="drop" id="dex-nopo-list" role="listbox">
                {options.map((n) => (
                  // 입력창이 포커스를 잃기 전에 고르도록 onMouseDown 을 쓴다
                  <li key={n.id} role="option" aria-selected="false" aria-disabled={!!got[n.id]} className={got[n.id] ? 'got' : ''}
                    onMouseDown={(e) => e.preventDefault()} onClick={() => { if (got[n.id]) return; setNopo(n); setDrop(false) }}>
                    <b>{n.name}</b>
                    {got[n.id] ? <em className="has">카드 있음</em> : favIds.has(n.id) && <em>찜</em>}
                    <small>
                      {n.district} {n.dong} · {n.menu || n.category}
                    </small>
                  </li>
                ))}
                {options.length === 0 && <li className="none">그런 이름의 노포가 없어유.</li>}
              </ul>
            )}
          </div>
        )}

        <b className="lb">2. 사진 올리기 (한 장만 올려도 돼유)</b>
        <div className="slots">
          {KINDS.map(([k, label]) => (
            <button key={k} type="button" className={views[k] ? 'has' : ''} onClick={() => startPick(k)}>
              {views[k] ? <img src={views[k]} alt={label} /> : <span>＋</span>}
              <small>{views[k] ? `${label} 바꾸기` : label}</small>
            </button>
          ))}
        </div>
        {/* capture 가 있으면 카메라가 바로 열리고, 없으면 갤러리(사진첩)에서 고른다 */}
        <input ref={cameraRef} type="file" accept="image/*" capture="environment" hidden onChange={pickFile} />
        <input ref={galleryRef} type="file" accept="image/*" hidden onChange={pickFile} />

        <b className="lb">3. 후기 쓰기</b>
        <ReviewFields stars={stars} body={body} onStars={setStars} onBody={setBody} />
        <p className="pubnote">
          {me
            ? '사진과 후기(닉네임)는 모두에게 보여유. 직접 찍은, 얼굴 없는 사진만 올려 줘유. 사진은 AI(미국 Anthropic)가 확인해유.'
            : '미리 보기라서 후기는 저장되지 않아유. 로그인하면 남길 수 있어유.'}
        </p>
        <div className="dxact two">
          <button
            type="button"
            className="go"
            disabled={!ready}
            onClick={submit}
          >
            확인받고 카드 받기
          </button>
          <button type="button" onClick={onClose}>
            취소
          </button>
        </div>
      </div>

      {ask && (
        <div className="pickway" onClick={() => setAsk(null)}>
          <div role="dialog" aria-modal="true" aria-label={`${KINDS.find(([k]) => k === ask)[1]} 넣기`} onClick={(e) => e.stopPropagation()}>
            <b>{KINDS.find(([k]) => k === ask)[1]}</b>
            <div>
              <button type="button" onClick={() => { cameraRef.current?.click(); setAsk(null) }}>
                <Ico name="camera" /> 카메라로 찍기
              </button>
              <button type="button" onClick={() => { galleryRef.current?.click(); setAsk(null) }}>
                <Ico name="photo" /> 갤러리에서 고르기
              </button>
            </div>
            <button type="button" className="no" onClick={() => setAsk(null)}>
              취소
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function BookPage({ needLogin, openDetail, toast }) {
  const [preview, setPreview] = useKept('book_preview', false)
  const [story, setStory] = useKept('book_story', false) // 달수 이야기 펼치기
  const { me } = useMe()
  const [favList, setFavList] = useState(null) // 로그인했으면 서버의 찜 (노포 id 목록)
  const { list, error } = useNopo()
  // 카드로 등록한 노포 { id: 등록한 날짜 }. 미리 보기용 예시 카드와 로그인한 사람의 카드는 따로 둔다
  // (한곳에 두면 로그인했을 때 예시 카드가 잠깐 떴다가 사라진다). 내 카드는 서버 답이 오기 전까지 null
  const [demoGot, setDemoGot] = useState(() => store('dex_got') || Object.fromEntries(mock.cards.map((c) => [c.nopo_id, c.acquired_at])))
  const [myGot, setMyGot] = useState(null)
  const got = me ? myGot : demoGot
  const setGot = me ? setMyGot : setDemoGot
  const [myPhotos, setMyPhotos] = useState(null) // 서버에 저장된 내 사진 { 노포 id: { out, menu } }. 답이 오기 전까지 null
  const devicePhotos = useDexPhotos() // 이 기기에만 있는 사진 (미리 보기, 서버 저장이 생기기 전에 올린 것)
  const photosOf = (id) => myPhotos?.[id] || devicePhotos[id]
  const [open, setOpen] = useState(null) // 크게 보는 카드의 노포 id
  const [askDel, setAskDel] = useState(false) // "카드를 지울까유?" 창
  const [deleting, setDeleting] = useState(false) // 지우는 중 (두 번 눌리지 않게)
  const [flipped, setFlipped] = useState(false) // 크게 보는 카드가 뒷면인지
  const skin = useSkin() // 입고 있는 달수 옷 (홈 화면 달수에 적용)
  const [reg, setReg] = useState(null) // 등록 화면: null 닫힘 | { first: 미리 고른 노포 }
  const [setKindKey, setSetKindKey] = useState('menu') // 도감 모음: 'menu' 메뉴 | 'gu' 지역구
  const [openSet, setOpenSet] = useState(null) // 펼쳐서 들어간 책 (예: '칼국수', '중구'). null 이면 책장
  const padRef = useRef(null)
  const [more, setMore] = useState(12) // 책 안에서 "아직 못 모은 집"을 몇 장까지 보여 줄지
  const [tierOn, setTierOn] = useState(null) // 모은 현황에서 누른 등급. 있으면 도감 카드를 그 등급만 보여 준다
  const cardsRef = useRef(null)

  // 로그인했으면 찜·카드는 서버(/api/favorites, /api/cards)에서 가져온다. 로그인 전 미리 보기는 예시 데이터
  useEffect(() => {
    if (!me) return
    api('/favorites').then((r) => setFavList(r.map((n) => n.id))).catch(() => setFavList([]))
    api('/cards').then((r) => setMyGot(Object.fromEntries(r.map((n) => [n.id, n.saved_at])))).catch(() => setMyGot({}))
    api('/cards/photos').then(setMyPhotos).catch(() => {})
  }, [me])

  if (!preview && !me) {
    return (
      <div className="me-login">
        <p>로그인하면 저장한 노포와 다녀온 노포를 모아 볼 수 있어유.</p>
        <button type="button" className="login" onClick={needLogin}>
          로그인하기
        </button>
        <button type="button" className="login preview" onClick={() => setPreview(true)}>
          로그인 없이 미리 보기
        </button>
      </div>
    )
  }

  if (!list || !got) return <p className="muted pad">{error ? '도감을 못 불러왔어유.' : '불러오는 중…'}</p>

  const byId = new Map(list.map((n) => [n.id, n]))
  const favorites = (me ? favList || [] : mock.favorites).map((id) => byId.get(id)).filter(Boolean)
  const cards = Object.keys(got)
    .map((id) => byId.get(+id))
    .filter(Boolean)
    .sort((a, b) => new Date(got[b.id]) - new Date(got[a.id]))
  const total = (tier) => list.filter((n) => n.tier === tier).length
  const opened = open != null && got[open] ? byId.get(open) : null
  const mine = (tier) => cards.filter((n) => n.tier === tier).length
  const shown = tierOn ? cards.filter((n) => n.tier === tierOn) : cards // 도감 카드 칸에 보여 줄 카드

  // 도감 모음: 지금 고른 종류(메뉴·지역구)와, 들어가 있는 책의 카드
  const setNow = SET_KINDS[setKindKey]
  const inBook = openSet ? cards.filter((n) => setNow.has(n, openSet)) : []
  // 그 책에서 아직 못 모은 집 (오래된 집부터)
  const missing = openSet ? list.filter((n) => setNow.has(n, openSet) && !got[n.id]).sort((a, b) => b.years - a.years) : []
  const inBookAll = inBook.length + missing.length
  // 모든 책: { id: "menu:칼국수", kind, key, ids: 그 책에 드는 노포 id 들 }
  const books = Object.entries(SET_KINDS).flatMap(([k, v]) =>
    v.keys.map((key) => ({ id: `${k}:${key}`, kind: k, key, ids: list.filter((n) => v.has(n, key)).map((n) => n.id) })),
  )
  const haveIn = (b, g = got) => b.ids.filter((id) => g[id]).length
  // 스페셜 달수: 책마다 무작위 한 집 { 책 id: 노포 id }, 계정마다 고정. 어느 집인지는 카드를 받아 봐야 안다
  const specials = specialsFor(books, me?.id)
  const specialIds = new Set(Object.values(specials))
  const bookNow = openSet ? books.find((b) => b.id === `${setKindKey}:${openSet}`) : null
  const bookDone = (key) => {
    const all = list.filter((n) => setNow.has(n, key))
    return all.length > 0 && all.every((n) => got[n.id])
  }
  function showCard(id) {
    setFlipped(false)
    setOpen(id)
  }
  // 책 안으로 들어가거나(key) 책장으로 나온다(null). 화면은 맨 위부터 보이게 한다
  function enterBook(key) {
    setOpenSet(key)
    setMore(12)
    requestAnimationFrame(() => {
      if (padRef.current?.parentElement) padRef.current.parentElement.scrollTop = 0
    })
  }

  // 카드 지우기: 카드·사진·후기를 함께 지운다. 서버는 후기가 남은 카드를 지우지 않아서 후기부터 지운다
  async function removeCard(nopo) {
    setDeleting(true)
    try {
      if (me) {
        await api(`/reviews/${nopo.id}`, { method: 'DELETE' })
        await api(`/cards/${nopo.id}`, { method: 'DELETE' })
        setMyPhotos((p) => {
          const next = { ...p }
          delete next[nopo.id]
          return next
        })
        // 노포지도의 대표 사진: 내 사진이 빠졌으니 남은 것 중 가장 최근 사진으로 바꾼다
        const left = await api(`/nopo/${nopo.id}/photos`).catch(() => [])
        nopo.photos = Object.fromEntries(['out', 'menu'].map((k) => [k, left.find((x) => x.kind === k)?.url]).filter(([, url]) => url))
      } else removeDexPhotos(nopo.id)
      const next = { ...got }
      delete next[nopo.id]
      if (!me) store('dex_got', next)
      setGot(next)
      setAskDel(false)
      setOpen(null)
      toast?.('카드를 지웠어유')
    } catch (e) {
      toast?.(e.message)
    }
    setDeleting(false)
  }

  // 카드 발급: 사진을 저장하고 카드를 만든다. 성공하면 { special, skins }, 실패하면 null
  async function register(nopo, files) {
    try {
      if (me) {
        const saved = await uploadCard(nopo.id, files)
        setMyPhotos((p) => ({ ...p, [nopo.id]: saved }))
        nopo.photos = { ...nopo.photos, ...saved } // 노포지도에도 새로 고침 없이 바로 보이게
      } else for (const k of Object.keys(files)) await saveDexPhoto(nopo.id, k, files[k])
    } catch (e) {
      toast?.(me ? e.message : '사진을 저장하지 못했어유. 저장 공간이 꽉 찼을 수 있어유.')
      return null
    }
    const next = { ...got, [nopo.id]: got[nopo.id] || new Date().toISOString() }
    if (!me) store('dex_got', next)
    setGot(next)
    // 이번 카드로 새로 열린 달수 옷 (책 id 목록)
    const skins = books.filter((b) => !skinUnlocked(haveIn(b), b.ids.length) && skinUnlocked(haveIn(b, next), b.ids.length)).map((b) => b.id)
    return { special: specialIds.has(nopo.id), skins, date: next[nopo.id] }
  }

  return (
    <div className="pad" ref={padRef}>
      {openSet ? (
        // ── 책 안: 그 모음의 카드만 모아 본다 ──
        <div className="bkin">
          <button type="button" className="bk-back" onClick={() => enterBook(null)}>
            ‹ 도감으로
          </button>
          <div className="bkh2" style={{ '--bc': BOOK_COLORS[setNow.keys.indexOf(openSet) % BOOK_COLORS.length] }}>
            <BookEmblem kindKey={setKindKey} name={openSet} />
            <div>
              <small>{setNow.label}</small>
              <h3>{bookName(openSet)} 도감</h3>
              <span className="prog">
                <i style={{ width: `${inBookAll ? Math.max(inBook.length ? 5 : 0, (inBook.length / inBookAll) * 100) : 0}%` }} />
              </span>
              <p>
                <b>{inBook.length}</b> / {inBookAll}곳 모았어유
              </p>
            </div>
          </div>
          {/* 해금: 이 책을 채워 갈수록 달수 옷이 드러나고, 마지막 단계에서 열린다 */}
          {(() => {
            const steps = stagesOf(inBookAll)
            const st = stageOf(inBook.length, inBookAll)
            const open = st === steps.length
            const next = steps[st]
            const spId = specials[bookNow.id]
            return (
              <div className="unl">
                <span className={`sk s${Math.round((st / steps.length) * 3)}`}>
                  <img className={skinOf(bookNow.id)} src={skinImg(skinOf(bookNow.id), true)} alt="" />
                </span>
                <div>
                  <b>{bookName(openSet)} 달수 옷</b>
                  <p>{open ? '열렸어유! 달수 옷장에서 입혀 봐유.' : `${next - inBook.length}곳 더 모으면 ${st + 1 === steps.length ? '옷이 열려유' : '조금 더 보여유'}.`}</p>
                  <ol>
                    {steps.map((n, i) => (
                      <li key={n} className={i < st ? 'on' : ''}>
                        {n}곳
                      </li>
                    ))}
                  </ol>
                  <p className="spn">{got[spId] ? `✦ 스페셜 달수를 찾았어유: ${byId.get(spId)?.name}` : '✦ 스페셜 달수가 이 책 어느 한 집에 숨어 있어유.'}</p>
                </div>
              </div>
            )
          })()}
          <div className="sec-row" style={{ paddingTop: 16 }}>
            <p className="sec" style={{ padding: 0 }}>
              모은 카드 <small>{inBook.length}장</small>
            </p>
            <button type="button" className="add" onClick={() => setReg({ first: null })}>
              + 등록하기
            </button>
          </div>
          <div className="dex">
            {inBook.map((n) => (
              <DexCard key={n.id} nopo={n} date={got[n.id]} special={specialIds.has(n.id)} onClick={() => showCard(n.id)} />
            ))}
          </div>
          {/* 아직 못 모은 집: 어디를 가야 이 책이 채워지는지 "?" 카드로 보여 준다. 누르면 그 집으로 등록 화면이 열린다 */}
          {missing.length > 0 ? (
            <>
              <p className="sec" style={{ padding: '22px 0 0' }}>
                아직 못 모은 집 <small>{missing.length}곳 · 다녀와서 등록하면 채워져유</small>
              </p>
              <div className="dex">
                {missing.slice(0, more).map((n) => (
                  <DexCard key={n.id} nopo={n} locked onClick={() => setReg({ first: n })} />
                ))}
              </div>
              {missing.length > more && (
                <button type="button" className="more" onClick={() => setMore(more + 12)}>
                  더 보기 ({missing.length - more}곳 남음)
                </button>
              )}
            </>
          ) : (
            <p className="muted" style={{ marginTop: 12 }}>
              다 모았어유! 이 책은 완성이에유.
            </p>
          )}
        </div>
      ) : story ? (
        <DalsuStory img={skin ? skinImg(skin) : avatar(false)} onBack={() => setStory(false)} />
      ) : (
        <>
{!me && (
      <div className="pv-note">
        <span>
          <b>예시 화면이에유.</b> 등록한 카드와 사진은 이 기기에만 저장돼유.
        </span>
        <button type="button" onClick={() => setPreview(false)}>
          닫기
        </button>
      </div>
      )}

      {/* 달수 프로필: 마이페이지 맨 위 카드와 같은 모양 */}
      <div className="mycard sign dalsu-pf">
        <div className="mywho">
          <img className="myav" src={skin ? skinImg(skin, true) : avatar()} alt="달수" />
          <div>
            <b>달수</b>
            <small>대전 노포 골목의 단골 수달</small>
          </div>
          <button type="button" onClick={() => (setStory(true), padRef.current?.scrollIntoView())}>
            이야기 보기
          </button>
        </div>
      </div>

      <p className="sec" style={{ padding: 0 }}>
        모은 현황{' '}
        <small>
          카드 {cards.length}장
        </small>
      </p>
      <div className="grades">
        {TIERS.map(([tier, range]) => (
          <button
            key={tier}
            type="button"
            className={`g-${tier}${tierOn === tier ? ' on' : ''}`}
            aria-pressed={tierOn === tier}
            onClick={() => {
              // 같은 칸을 다시 누르면 전체 보기로 돌아간다
              setTierOn(tierOn === tier ? null : tier)
              if (tierOn !== tier) requestAnimationFrame(() => cardsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
            }}
          >
            <b>{tier}</b>
            <small>{range}</small>
            <span className="num">
              <em>{mine(tier)}</em> / {total(tier)}
            </span>
          </button>
        ))}
      </div>

      <div className="sec-row" ref={cardsRef}>
        <p className="sec" style={{ padding: 0 }}>
          도감 카드 <small>{tierOn ? `${tierOn} ${shown.length}장` : `${cards.length}장`}</small>
        </p>
        <button type="button" className="add" onClick={() => setReg({ first: null })}>
          + 등록하기
        </button>
      </div>
      {cards.length > 0 ? (
        <p className="muted" style={{ marginTop: 6 }}>
          카드를 누르면 크게 보이고, 한 번 더 누르면 뒤집혀서 올린 사진이 나와유.
        </p>
      ) : (
        <div className="dex-empty">
          <img src={avatar()} alt="" />
          <div>
            <h3>아직 모은 카드가 없어유</h3>
            <ol>
              <li>
                <b>+ 등록하기</b>를 눌러유
              </li>
              <li>
                다녀온 노포의 <b>가게나 메뉴 사진</b>을 올려유
              </li>
              <li>
                카드가 생겨유. 누르면 커지고, <b>또 누르면 뒤집혀유</b>
              </li>
            </ol>
          </div>
        </div>
      )}
      {tierOn && (
        <p className="tier-note">
          <b>{tierOn}</b> 등급만 보는 중이에유.
          <button type="button" onClick={() => setTierOn(null)}>
            전체 보기
          </button>
        </p>
      )}
      {tierOn && cards.length > 0 && shown.length === 0 && <p className="muted">아직 {tierOn} 등급 카드가 없어유.</p>}
      <div className="dex">
        {shown.map((n) => (
          <DexCard key={n.id} nopo={n} date={got[n.id]} special={specialIds.has(n.id)} onClick={() => showCard(n.id)} />
        ))}
      </div>

      <p className="sec" style={{ padding: '22px 0 0' }}>
        도감 모음 <small>책을 누르면 펼쳐져유</small>
      </p>
      {/* 같은 카드를 메뉴·지역구 책으로 묶는다. 책을 누르면 그 책 안으로 들어간다 */}
      <div className="seg three" style={{ marginTop: 10 }}>
        {Object.entries(SET_KINDS).map(([k, v]) => (
          <button key={k} type="button" className={setKindKey === k ? 'on' : ''} onClick={() => setSetKindKey(k)}>
            {v.label.replace(' 도감', '')}
          </button>
        ))}
      </div>
      <div className="shelf2" style={{ '--n': setNow.keys.length }}>
        <div className="books">
          {setNow.keys.map((key, i) => (
            <button
              key={key}
              type="button"
              className={`bk2${bookDone(key) ? ' done' : ''}${setKindKey === 'menu' ? '' : ' mid'}`}
              style={{ '--bc': BOOK_COLORS[i % BOOK_COLORS.length] }}
              aria-label={`${bookName(key)} 도감 열기`}
              onClick={() => enterBook(key)}
            >
              <BookArt emblem={setKindKey === 'menu'} />
              <BookEmblem kindKey={setKindKey} name={key} />
              <b className={spineName(key).length >= 5 ? 'xlong' : spineName(key).length >= 4 ? 'long' : ''}>{spineName(key)}</b>
            </button>
          ))}
        </div>
        {/* 선반: 책마다 모은 수를 이름표로 붙인다 */}
        <div className="plank">
          {setNow.keys.map((key) => (
            <span key={key}>
              <b>{cards.filter((n) => setNow.has(n, key)).length}</b> / {list.filter((n) => setNow.has(n, key)).length}
            </span>
          ))}
        </div>
      </div>
      {/* 달수 옷장: 책을 채워서 연 옷을 홈 화면 달수에게 입힌다 */}
      <p className="sec" style={{ padding: '26px 0 0' }}>
        달수 옷장 <small>책을 채우면 열려유</small>
      </p>
      <div className="closet">
        <button type="button" className={!skin ? 'on' : ''} onClick={() => wearSkin(null)}>
          <span className="sk s3 base">
            <img src={avatar()} alt="" />
          </span>
          <b>기본 옷</b>
          <small>앞치마</small>
        </button>
        {books.map((b) => {
          const have = haveIn(b)
          const open = skinUnlocked(have, b.ids.length) || (!me && PREVIEW_SKINS.includes(b.id))
          const steps = stagesOf(b.ids.length)
          const img = skinOf(b.id)
          return (
            <button
              key={b.id}
              type="button"
              className={`${open ? '' : 'lock'}${skin === img && open ? ' on' : ''}`}
              onClick={() => {
                if (!open) return toast?.(`${bookName(b.key)} 도감을 ${steps[steps.length - 1]}곳 모으면 열려유 (지금 ${have}곳)`)
                wearSkin(img)
                toast?.('홈 화면 달수가 갈아입었어유')
              }}
            >
              <span className={`sk s${open ? 3 : Math.round((stageOf(have, b.ids.length) / steps.length) * 3)}`}>
                <img className={img} src={skinImg(img, true)} alt="" />
              </span>
              <b>{bookName(b.key)}</b>
              <small>{open ? (skin === img ? '입는 중' : '눌러서 입히기') : `${have} / ${steps[steps.length - 1]}곳`}</small>
            </button>
          )
        })}
      </div>
        </>
      )}

      {/* 카드 크게 보기: 카드를 누르면 뒤집힌다. 앞면은 달수, 뒷면은 올린 사진 */}
      {opened && (
        <div
          className="dxview"
          onClick={(e) => {
            if (e.target === e.currentTarget) setOpen(null)
          }}
        >
          <div className="dxbox">
            <button type="button" className="flipbox" aria-label="카드 뒤집기" onClick={() => setFlipped(!flipped)}>
              <div className={`flip${flipped ? ' on' : ''}`}>
                <DexCard nopo={opened} date={got[opened.id]} special={specialIds.has(opened.id)} big />
                <DexCardBack nopo={opened} photos={photosOf(opened.id)} date={got[opened.id]} big />
              </div>
            </button>
            <p className="fliphint">↻ 카드를 누르면 {flipped ? '앞면(달수)' : '뒷면(사진)'}으로 뒤집혀유</p>
            <div className="dxact two">
              {/* 서버에 사진이 없는 카드(전에 이 기기에만 저장한 것 등)는 사진을 다시 넣을 수 있다 */}
              {me && myPhotos && !myPhotos[opened.id] && (
                <button type="button" className="go" style={{ gridColumn: '1 / -1' }} onClick={() => { setOpen(null); setReg({ first: opened }) }}>
                  사진 다시 넣기
                </button>
              )}
              <button type="button" onClick={() => openDetail?.(opened)}>
                가게 정보
              </button>
              <button type="button" onClick={() => setOpen(null)}>
                닫기
              </button>
            </div>
            <button type="button" className="dxdel" onClick={() => setAskDel(true)}>
              카드 지우기
            </button>
          </div>
          {askDel && (
            <div className="pickway">
              <div role="dialog" aria-modal="true" aria-label="카드 지우기">
                <b>{opened.name} 카드를 지울까유?</b>
                <p className="muted">{me ? '올린 사진과 후기도 모두 지워지고 되돌릴 수 없어유.' : '올린 사진도 모두 지워지고 되돌릴 수 없어유.'}</p>
                <div>
                  <button type="button" disabled={deleting} onClick={() => removeCard(opened)}>
                    {deleting ? '지우는 중…' : '지우기'}
                  </button>
                  <button type="button" autoFocus disabled={deleting} onClick={() => setAskDel(false)}>
                    그냥 두기
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
      {reg && <Register me={me} list={list} favorites={favorites} got={got} first={reg.first} toast={toast} onDone={register} onClose={() => setReg(null)} />}
    </div>
  )
}

// 로그인 없이 미리 보기에서도 입혀 볼 수 있게 처음부터 열어 두는 옷
const PREVIEW_SKINS = ['menu:칼국수', 'gu:중구']

// 달수 이야기: 마이페이지 안쪽 화면처럼 넘어가는 캐릭터 소개 페이지
const DALSU_INFO = [
  ['이름', '달수'],
  ['고향', '대전 갑천'],
  ['하는 일', '노포 골목의 단골이자 막내 일꾼'],
  ['자주 가는 곳', '대전역 앞, 중앙시장, 은행동·대흥동 골목'],
  ['좋아하는 것', '칼국수, 두부두루치기, 보리차, 오래된 간판'],
  ['싫어하는 것', '음식 남기기, "대전은 노잼"이라는 말'],
  ['자랑거리', '통통한 배. 노포 음식을 너무 맛있게 먹어서 생겼어유'],
]
const DALSU_ITEMS = [
  ['머리 수건', 'M4 13.5C4 8.8 7.6 5 12 5s8 3.8 8 8.5zM4 13.5h16M20 13.5l2 3.5M20 13.5l2.5-1.8', '처음 일을 도운 칼국숫집 사장님이 묶어 준 수건'],
  ['쪽빛 앞치마', 'M9 3.5h6V7l3.5 2.5V20.5h-13V9.5L9 7zM9 7c1.5 1 4.5 1 6 0M9.5 13.5h5v3.5h-5zM5.5 9.5L3 8M18.5 9.5L21 8', '여러 노포에서 돌려 입다 물려받은 앞치마'],
  ['양은 주전자', 'M5.5 19.5h11l-1.2-8H6.7zM6.7 11.5C6.7 8.5 8.9 6.5 11 6.5s4.3 2 4.3 5M11 6.5V4.5M15.8 14l4.2-3.5v2.2M6.2 14c-2.2 0-2.7 3.2-.6 3.6', '"일단 물부터 한 잔 해유" 손님을 반기는 마음'],
  ['은색 국자', 'M3.5 12.5h8a4 4 0 0 1-8 0zM10 12.5L20.5 3.5', '국물 맛을 보는 도구. 믿고 추천하는 눈'],
]
function DalsuStory({ img, onBack }) {
  return (
    <div className="dstory">
      <button type="button" className="myback" onClick={onBack}>
        ‹ 도감
      </button>
      <div className="mycard sign dst-hero">
        <div>
          <img src={img} alt="달수" />
          <small>대전 노포 골목의 단골 수달</small>
          <h2>달수</h2>
          <p>
            <span>#느긋함</span>
            <span>#늘웃음</span>
            <span>#정직함</span>
          </p>
        </div>
      </div>
      <section className="mycard">
        <h3>프로필</h3>
        <dl className="dst-info">
          {DALSU_INFO.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section className="mycard">
        <h3>노포에 온 날</h3>
        <img className="dst-pic" src="/img/gapcheon.webp" alt="갑천 자전거길과 강가 풍경" />
        <p className="dst-text">
          어느 겨울밤, 갑천을 따라 헤엄치던 달수는 처음으로 원도심까지 올라왔어유. 추위에 떨던 달수에게 골목 끝 칼국숫집 사장님이 따뜻한 보리차 한 잔을 내밀었고, 그날 먹은 국수 한 그릇에 반했어유.
        </p>
        <p className="dst-text">
          그 뒤로 밤마다 골목에 올라와 설거지를 돕고, 국물 맛을 보고, 손님을 안내했어유. 그렇게 노포 골목의 단골이자 막내 일꾼이 됐어유.
        </p>
      </section>
      <section className="mycard">
        <h3>달수가 들고 있는 것</h3>
        <ul className="dst-items">
          {DALSU_ITEMS.map(([k, d, v]) => (
            <li key={k}>
              <b>
                <Ico d={d} />
                {k}
              </b>
              <span>{v}</span>
            </li>
          ))}
        </ul>
      </section>
      <section className="mycard">
        <h3>달수의 말버릇</h3>
        <p className="dst-say">뭐가 땡겨유?</p>
        <p className="dst-say">찾아 놨어유.</p>
        <p className="dst-say">가기 전에 한번 확인해 봐유.</p>
      </section>
    </div>
  )
}
