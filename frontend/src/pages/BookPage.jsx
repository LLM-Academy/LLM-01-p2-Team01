// 도감: 찜한 노포·도감 카드 (기획서 MVP 저장, 후순위 도감).
// 로그인한 사용자만 쓴다 (CLAUDE.md). 소셜 로그인이 붙기 전까지는 로그인 안내가 보이고,
// "로그인 없이 미리 보기"를 누르면 예시 데이터(mocks/book.json)로 채운 화면을 볼 수 있다.
// 카드는 "+ 등록하기"에서 가게를 고르고 외부 사진·메뉴 사진을 넣어 등록한다. 사진은 등록할 때만 넣는다.
// 등록한 카드와 사진은 이 기기의 브라우저에만 저장된다. 로그인이 붙으면 /api/favorites, /api/cards 로 바꾼다.
import { useEffect, useRef, useState } from 'react'
import CatIcon from '../components/CatIcon.jsx'
import DexCard from '../components/DexCard.jsx'
import mock from '../mocks/book.json'
import { KIND_LABEL, saveDexPhoto, useDexPhotos } from '../lib/dex.js'
import { avatar, store, useNopo } from '../lib/shared.js'

// 업력 등급 (기획서 4-3 노포 도감). 한정판(모은 노포가 문을 닫았을 때)은 아직 해당 노포가 없어 모은 현황에서 뺐다
const TIERS = [
  ['일반', '30~39년'],
  ['희귀', '40~49년'],
  ['전설', '50년 넘음'],
]
// 메뉴별 도감 (기획서 데이터 현황의 메뉴 태그)
const MENU_SETS = ['칼국수', '국밥', '냉면', '두루치기']
// 구별 도감: 대전 5개 구
const GU_SETS = ['동구', '중구', '서구', '유성구', '대덕구']
// 책 표지 색 (책장에 꽂힌 순서대로 돌려 쓴다)
const BOOK_COLORS = ['#EBDDB2', '#C7D5DE', '#CBD8BF', '#E8C9A9', '#DDC8D6'] // 한지 물들인 색: 치자(노랑)·쪽(푸른빛)·쑥(풀빛)·감물(주황)·오미자(연보라)
// 메뉴별 책 표지에 붙일 음식 그림 (CatIcon 의 업종 그림을 빌려 쓴다)
const MENU_ICON = { 칼국수: '면', 국밥: '밥·국', 냉면: '면', 두루치기: '고기' }

// 책 한 권 그림 (직접 그린 SVG): 한지를 실로 엮은 옛 책. 오른쪽을 다섯 구멍으로 꿰매고(오침 제본),
// 왼쪽 위에 세로 제목 띠를 붙였다. 표지 색은 --bc
// emblem: 그림 붙이는 동그란 한지를 그릴지 (구별 책은 붙일 그림이 없어 그리지 않는다)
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
      {/* 제목 띠 (제첨) */}
      <rect x="15" y="15" width="31" height="94" fill="#FFFDF6" stroke="#4A3524" strokeWidth="2.4" />
      <rect x="18" y="18" width="25" height="88" fill="none" stroke="#4A3524" strokeWidth="0.9" opacity=".55" />
      {/* 그림 붙이는 동그란 한지 */}
      {emblem && <circle cx="71" cy="60" r="21" fill="#FFFDF6" stroke="#4A3524" strokeWidth="2.4" />}
      {/* 낙관(붉은 도장) */}
      <g transform="rotate(-6 80 130)">
        <rect x="70" y="120" width="20" height="20" rx="2.5" fill="#C2392D" />
        <path d="M74.5 125h11M74.5 130h11M74.5 135h11M80 124v12" stroke="#FFFDF6" strokeWidth="1.6" strokeLinecap="round" />
      </g>
    </svg>
  )
}
// 표지 딱지에 들어갈 음식 그림. 메뉴별 책에만 있다 (구별 책은 제목과 같은 글자를 또 넣게 돼서 뺐다)
function BookEmblem({ kindKey, name }) {
  return kindKey === 'menu' ? <CatIcon cat={MENU_ICON[name]} className="em" /> : null
}

// 모음별 도감의 종류: 이름과, 어떤 노포가 그 모음에 들어가는지
const SET_KINDS = {
  menu: { label: '메뉴별 도감', keys: MENU_SETS, has: (n, key) => n.tags.includes(key) },
  gu: { label: '구별 도감', keys: GU_SETS, has: (n, key) => n.district === key },
}
const KINDS = Object.entries(KIND_LABEL)

// 카드 등록 화면: 가게 고르기 → 외부 사진·메뉴 사진 넣기 → 등록
function Register({ list, favorites, got, first, onDone, onClose }) {
  const [nopo, setNopo] = useState(first || null)
  const [q, setQ] = useState('')
  const [files, setFiles] = useState({}) // { out: File, menu: File }
  const [views, setViews] = useState({}) // 고른 사진 미리 보기 주소
  const [busy, setBusy] = useState(false)
  const inputs = { out: useRef(null), menu: useRef(null) }

  // 화면을 닫을 때 미리 보기 주소를 정리한다
  const viewsRef = useRef(views)
  useEffect(() => {
    viewsRef.current = views
  }, [views])
  useEffect(() => () => Object.values(viewsRef.current).forEach((u) => URL.revokeObjectURL(u)), [])

  const [drop, setDrop] = useState(false) // 드롭다운이 열려 있는지
  const word = q.trim()
  // 드롭다운 목록: 글자를 쳤을 때만, 그 글자가 이름에 들어간 집만 (이미 카드가 있는 집은 뺀다). 찜한 집이 먼저, 그다음 가나다순
  const favIds = new Set(favorites.map((n) => n.id))
  const options = word
    ? list
        .filter((n) => !got[n.id] && n.name.includes(word))
        .sort((x, y) => favIds.has(y.id) - favIds.has(x.id) || x.name.localeCompare(y.name, 'ko'))
    : []

  function pickFile(kind, e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (views[kind]) URL.revokeObjectURL(views[kind])
    setFiles((p) => ({ ...p, [kind]: file }))
    setViews((p) => ({ ...p, [kind]: URL.createObjectURL(file) }))
  }

  const ready = nopo && (files.out || files.menu) && !busy

  return (
    <div
      className="dxview"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="dxreg">
        <h3>도감 카드 등록</h3>
        <p className="muted">다녀온 노포를 고르고 사진을 넣어 주셔유. 사진은 한 장만 있어도 돼유.</p>

        <b className="lb">1. 어느 집이에유?</b>
        {nopo ? (
          <div className="sel">
            <span>
              <b>{nopo.name}</b>
              <small>
                {nopo.district} {nopo.dong} · {nopo.tier} · 인허가 기준 {nopo.years}년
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
                  <li key={n.id} role="option" aria-selected="false" onMouseDown={(e) => e.preventDefault()} onClick={() => { setNopo(n); setDrop(false) }}>
                    <b>{n.name}</b>
                    {favIds.has(n.id) && <em>찜</em>}
                    <small>
                      {n.district} {n.dong} · {n.menu || n.category}
                    </small>
                  </li>
                ))}
                {options.length === 0 && <li className="none">그런 이름의 노포가 없거나 이미 등록했어유.</li>}
              </ul>
            )}
          </div>
        )}

        <b className="lb">2. 사진 넣기</b>
        <div className="slots">
          {KINDS.map(([k, label]) => (
            <button key={k} type="button" className={views[k] ? 'has' : ''} onClick={() => inputs[k].current?.click()}>
              {views[k] ? <img src={views[k]} alt={label} /> : <span>＋</span>}
              <small>{views[k] ? `${label} 바꾸기` : label}</small>
              <input ref={inputs[k]} type="file" accept="image/*" capture="environment" hidden onChange={(e) => pickFile(k, e)} />
            </button>
          ))}
        </div>

        <div className="dxact two">
          <button
            type="button"
            className="go"
            disabled={!ready}
            onClick={async () => {
              setBusy(true)
              const ok = await onDone(nopo, files)
              if (!ok) setBusy(false)
            }}
          >
            {busy ? '등록하는 중…' : '카드 등록'}
          </button>
          <button type="button" onClick={onClose}>
            취소
          </button>
        </div>
      </div>
    </div>
  )
}

export default function BookPage({ needLogin, openDetail, toast }) {
  const [preview, setPreview] = useState(false)
  const { list, error } = useNopo()
  // 카드로 등록한 노포 { id: 등록한 날짜 }
  const [got, setGot] = useState(() => store('dex_got') || Object.fromEntries(mock.cards.map((c) => [c.nopo_id, c.acquired_at])))
  const [kind, setKind] = useState('out') // 모아 보는 버전: 'out' 외부 사진 | 'menu' 메뉴 사진
  const photos = useDexPhotos() // 등록한 사진 { 노포 id: { out, menu } } (lib/dex.js)
  const [open, setOpen] = useState(null) // 크게 보는 카드의 노포 id
  const [reg, setReg] = useState(null) // 등록 화면: null 닫힘 | { first: 미리 고른 노포 }
  const [setKindKey, setSetKindKey] = useState('menu') // 모음별 도감: 'menu' 메뉴별 | 'gu' 구별
  const [openSet, setOpenSet] = useState(null) // 펼쳐서 들어간 책 (예: '칼국수', '중구'). null 이면 책장
  const padRef = useRef(null)
  const [more, setMore] = useState(12) // 책 안에서 "아직 못 모은 집"을 몇 장까지 보여 줄지
  const [tierOn, setTierOn] = useState(null) // 모은 현황에서 누른 등급. 있으면 도감 카드를 그 등급만 보여 준다
  const cardsRef = useRef(null)

  if (!preview) {
    return (
      <div className="gate">
        <img src={avatar(false)} alt="" />
        <p className="sec" style={{ justifyContent: 'center', padding: 0 }}>
          달수의 노포 도감
        </p>
        <p>로그인하면 저장한 노포와 다녀온 노포를 모아 볼 수 있어유.</p>
        <button type="button" className="ghost" onClick={needLogin}>
          로그인하기
        </button>
        <br />
        <button type="button" className="ghost preview" onClick={() => setPreview(true)}>
          로그인 없이 미리 보기
        </button>
      </div>
    )
  }

  if (!list) return <p className="muted pad">{error ? '도감을 못 불러왔어유.' : '불러오는 중…'}</p>

  const byId = new Map(list.map((n) => [n.id, n]))
  const favorites = mock.favorites.map((id) => byId.get(id)).filter(Boolean)
  const cards = Object.keys(got)
    .map((id) => byId.get(+id))
    .filter(Boolean)
    .sort((a, b) => new Date(got[b.id]) - new Date(got[a.id]))
  const total = (tier) => list.filter((n) => n.tier === tier).length
  const opened = open != null && got[open] ? byId.get(open) : null
  const mine = (tier) => cards.filter((n) => n.tier === tier).length
  const shown = tierOn ? cards.filter((n) => n.tier === tierOn) : cards // 도감 카드 칸에 보여 줄 카드

  // 모음별 도감: 지금 고른 종류(메뉴별·구별)와, 들어가 있는 책의 카드
  const setNow = SET_KINDS[setKindKey]
  const inBook = openSet ? cards.filter((n) => setNow.has(n, openSet)) : []
  // 그 책에서 아직 못 모은 집 (오래된 집부터)
  const missing = openSet ? list.filter((n) => setNow.has(n, openSet) && !got[n.id]).sort((a, b) => b.years - a.years) : []
  const inBookAll = inBook.length + missing.length
  const bookDone = (key) => {
    const all = list.filter((n) => setNow.has(n, key))
    return all.length > 0 && all.every((n) => got[n.id])
  }
  // 책 안으로 들어가거나(key) 책장으로 나온다(null). 화면은 맨 위부터 보이게 한다
  function enterBook(key) {
    setOpenSet(key)
    setMore(12)
    requestAnimationFrame(() => {
      if (padRef.current?.parentElement) padRef.current.parentElement.scrollTop = 0
    })
  }

  // 카드 등록: 사진을 저장하고 카드를 만든다. 성공하면 true
  async function register(nopo, files) {
    try {
      for (const [k] of KINDS) if (files[k]) await saveDexPhoto(nopo.id, k, files[k])
    } catch {
      toast?.('사진을 저장하지 못했어유. 저장 공간이 꽉 찼을 수 있어유.')
      return false
    }
    const next = { ...got, [nopo.id]: new Date().toISOString() }
    store('dex_got', next)
    setGot(next)
    setReg(null)
    setKind(files.out ? 'out' : 'menu')
    toast?.(`${nopo.name} 카드를 등록했어유`)
    return true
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
              <h3>{openSet} 도감</h3>
              <span className="prog">
                <i style={{ width: `${inBookAll ? Math.max(inBook.length ? 5 : 0, (inBook.length / inBookAll) * 100) : 0}%` }} />
              </span>
              <p>
                <b>{inBook.length}</b> / {inBookAll}곳 모았어유
              </p>
            </div>
          </div>
          <div className="sec-row" style={{ paddingTop: 14 }}>
            <div className="seg" style={{ margin: 0, flex: 1 }}>
              {KINDS.map(([k, label]) => (
                <button key={k} type="button" className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>
                  {label}
                </button>
              ))}
            </div>
            <button type="button" className="add" onClick={() => setReg({ first: null })}>
              + 등록하기
            </button>
          </div>
          <div className="dex">
            {inBook.map((n) => (
              <DexCard key={n.id} nopo={n} kind={kind} photo={photos[n.id]?.[kind]} date={got[n.id]} onClick={() => setOpen(n.id)} />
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
                  <DexCard key={n.id} nopo={n} kind={kind} locked onClick={() => setReg({ first: n })} />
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
      ) : (
        <>
      <div className="pv-note">
        <span>
          <b>예시 화면이에유.</b> 등록한 카드와 사진은 이 기기에만 저장돼유.
        </span>
        <button type="button" onClick={() => setPreview(false)}>
          닫기
        </button>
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
      {/* 같은 카드를 외부 사진 버전과 메뉴 사진 버전으로 따로 모아 본다 */}
      <div className="seg" style={{ marginTop: 10 }}>
        {KINDS.map(([k, label]) => (
          <button key={k} type="button" className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>
            {label}
          </button>
        ))}
      </div>
      {tierOn && (
        <p className="tier-note">
          <b>{tierOn}</b> 등급만 보는 중이에유.
          <button type="button" onClick={() => setTierOn(null)}>
            전체 보기
          </button>
        </p>
      )}
      {cards.length === 0 && <p className="muted">"+ 등록하기"로 다녀온 노포의 사진을 넣으면 카드가 생겨유.</p>}
      {tierOn && cards.length > 0 && shown.length === 0 && <p className="muted">아직 {tierOn} 등급 카드가 없어유.</p>}
      <div className="dex">
        {shown.map((n) => (
          <DexCard key={n.id} nopo={n} kind={kind} photo={photos[n.id]?.[kind]} date={got[n.id]} onClick={() => setOpen(n.id)} />
        ))}
      </div>

      <p className="sec" style={{ padding: '22px 0 0' }}>
        모음별 도감 <small>책을 누르면 펼쳐져유</small>
      </p>
      {/* 같은 카드를 메뉴별·구별 책으로 묶는다. 책을 누르면 그 책 안으로 들어간다 */}
      <div className="seg" style={{ marginTop: 10 }}>
        {Object.entries(SET_KINDS).map(([k, v]) => (
          <button key={k} type="button" className={setKindKey === k ? 'on' : ''} onClick={() => setSetKindKey(k)}>
            {v.label}
          </button>
        ))}
      </div>
      <div className="shelf2" style={{ '--n': setNow.keys.length }}>
        <div className="books">
          {setNow.keys.map((key, i) => (
            <button
              key={key}
              type="button"
              className={`bk2${bookDone(key) ? ' done' : ''}`}
              style={{ '--bc': BOOK_COLORS[i % BOOK_COLORS.length] }}
              aria-label={`${key} 도감 열기`}
              onClick={() => enterBook(key)}
            >
              <BookArt emblem={setKindKey === 'menu'} />
              <BookEmblem kindKey={setKindKey} name={key} />
              <b className={key.length >= 4 ? 'long' : ''}>{key}</b>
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
        </>
      )}

      {/* 카드 크게 보기: 외부·메뉴 버전을 넘겨 본다. 사진은 등록할 때만 넣는다 */}
      {opened && (
        <div
          className="dxview"
          onClick={(e) => {
            if (e.target === e.currentTarget) setOpen(null)
          }}
        >
          <div className="dxbox">
            <div className="seg">
              {KINDS.map(([k, label]) => (
                <button key={k} type="button" className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>
                  {label}
                </button>
              ))}
            </div>
            <DexCard nopo={opened} kind={kind} photo={photos[opened.id]?.[kind]} date={got[opened.id]} big />
            <div className="dxact two">
              <button type="button" onClick={() => openDetail?.(opened)}>
                가게 정보
              </button>
              <button type="button" onClick={() => setOpen(null)}>
                닫기
              </button>
            </div>
          </div>
        </div>
      )}
      {reg && <Register list={list} favorites={favorites} got={got} first={reg.first} onDone={register} onClose={() => setReg(null)} />}
    </div>
  )
}
