// 마이페이지: 첫 화면은 다섯 묶음(내 정보 · 나의 노포 취향 · 나의 기록 · 고객센터 · 계정), 누르면 그 내용이 열린다.
// 카테고리: 저장한 노포 · 저장한 코스 · 추천받은 기록 · 다녀온 곳(도감) · 취향 설정 · 내 정보 수정 · 계정
// 로그인한 사용자만 (CLAUDE.md). 데이터는 /api/me* (docs/api.md "마이페이지")
import { useEffect, useRef, useState } from 'react'
import { PRIO, api, onLike, setLike, shrinkImage, useMe } from '../lib/me.js'
import { avatar, useNopo } from '../lib/shared.js'
import Ico from '../components/Ico.jsx'
import { SavedCourses } from './CoursePage.jsx'
import { About, Faq } from './HelpCenter.jsx'

// 선 그림 (하단 메뉴와 같은 모양)
const CATS = [
  { key: 'favorites', icon: 'M12 20.5C7 16.6 3.5 13.4 3.5 9.4A4.7 4.7 0 0 1 12 6.7a4.7 4.7 0 0 1 8.5 2.7c0 4-3.5 7.2-8.5 11.1z', label: '저장한 노포', count: (m) => m.counts.favorites },
  { key: 'courses', icon: 'M6 15.8a2.2 2.2 0 1 1 0 4.4 2.2 2.2 0 0 1 0-4.4zM18 3.8a2.2 2.2 0 1 1 0 4.4 2.2 2.2 0 0 1 0-4.4zM8.2 18H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6.8', label: '저장한 코스', count: (m) => m.counts.courses },
  { key: 'history', icon: 'M5 3.5h14v17l-2.3-1.6-2.4 1.6-2.3-1.6-2.3 1.6-2.4-1.6L5 20.5zM9 8.5h6M9 12.5h6', label: '추천받은 기록', count: (m) => m.counts.history },
  { key: 'visited', icon: 'M6.5 3.5H19v17H6.5A2.5 2.5 0 0 1 4 18V6a2.5 2.5 0 0 1 2.5-2.5zM4 18a2.5 2.5 0 0 1 2.5-2.5H19M9 9.2l2 2 3.8-3.8', label: '다녀온 곳', count: (m) => m.counts.visited },
  { key: 'pref', icon: 'M4 7h8M18 7h2M4 17h2M12 17h8M15 4.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM9 14.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5z', label: '취향 설정', sub: '좋아하는 것 · 자주 가는 동네' },
  { key: 'profile', icon: 'M12 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8zM4.5 20c.8-3.6 3.8-5 7.5-5s6.7 1.4 7.5 5', label: '내 정보 수정', sub: '닉네임 · 프로필 사진' },
  { key: 'faq', icon: 'M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17zM9.6 9.6a2.4 2.4 0 1 1 3.5 2.1c-.8.4-1.1.9-1.1 1.8M12 16.4v.1', label: '자주 묻는 질문', sub: '노포 기준 · 추천 · 도감 · 계정' },
  { key: 'about', icon: 'M12 3.5a8.5 8.5 0 1 1 0 17 8.5 8.5 0 0 1 0-17zM12 11v5.5M12 7.6v.1', label: '서비스 안내', sub: '정보 출처 · 만든 사람들' },
  { key: 'account', icon: 'M12 3l7.5 3v5.5c0 4.5-3 7.8-7.5 9.5-4.5-1.7-7.5-5-7.5-9.5V6zM9 12l2 2 4-4', label: '내 계정', sub: '로그인 정보 · 개인정보 · 탈퇴' },
]
const TITLE = { taste: '나의 노포 취향', ...Object.fromEntries(CATS.map((c) => [c.key, c.label])) }

const tier = (years) => (years >= 50 ? '전설' : years >= 40 ? '희귀' : '일반')
const when = (iso) => {
  const d = new Date(iso)
  return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')} ${'일월화수목금토'[d.getDay()]} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export default function MyPage({ toast, openDetail }) {
  const { me, setMe, needLogin, refreshMe } = useMe()
  const [view, setView] = useState('home')
  const [askOut, setAskOut] = useState(false) // 로그아웃 확인 창
  const top = useRef(null)

  // 다른 탭에서 찜·카드·기록이 바뀌었을 수 있어서, 마이페이지를 열 때마다 숫자를 새로 받는다
  useEffect(() => {
    refreshMe()
  }, [refreshMe])

  const go = (v) => {
    setView(v)
    if (v === 'home') refreshMe() // 저장한 코스를 지우고 돌아오면 개수가 바뀐다
    top.current?.scrollIntoView()
  }

  if (!me) {
    return (
      <div className="gate">
        <img src={avatar(false)} alt="" />
        <p className="sec" style={{ justifyContent: 'center', padding: 0 }}>
          마이페이지
        </p>
        <p>로그인하면 저장한 노포, 추천받은 기록, 내 노포 취향을 볼 수 있어유.</p>
        <button type="button" className="ghost" onClick={needLogin}>
          로그인하기
        </button>
      </div>
    )
  }

  return (
    <div className="my" ref={top}>
      {view === 'home' ? (
        <>
          <div className="mycard sign">
            <div className="mywho">
              <Avatar me={me} />
              <div>
                <b>{me.nickname || '이름 없음'}</b>
                <small>노포 탐방 {me.days}일째</small>
              </div>
              <button type="button" onClick={() => go('profile')}>
                내 정보 수정
              </button>
            </div>
          </div>
          <div className="mycard">
            <h3>나의 노포 취향</h3>
            <button type="button" className="mytop" onClick={() => go('taste')}>
              <strong>{me.taste.label}</strong>
              <span>자세히 ›</span>
            </button>
            <Row cat="pref" go={go} />
          </div>
          <div className="mycard">
            <h3>나의 기록</h3>
            {CATS.filter((c) => c.count).map((c) => (
              <Row key={c.key} cat={c.key} go={go} n={c.count(me)} />
            ))}
          </div>
          <div className="mycard">
            <h3>고객센터</h3>
            {['faq', 'about'].map((k) => (
              <Row key={k} cat={k} go={go} />
            ))}
          </div>
          <div className="mycard">
            <h3>계정</h3>
            <Row cat="account" go={go} />
            <button type="button" className="myline" onClick={() => setAskOut(true)}>
              <Ico name="exit" />
              <span>로그아웃</span>
            </button>
          </div>
          {/* 로그인 창과 같은 아래에서 올라오는 창 */}
          <div className={`sheet${askOut ? ' on' : ''}`} onClick={(e) => e.target === e.currentTarget && setAskOut(false)}>
            <div className="box" role="dialog" aria-modal="true" aria-labelledby="out-title">
              <h3 id="out-title">로그아웃 하시겠습니까?</h3>
              <p>다시 로그인하면 찜·도감·기록은 그대로 있어유.</p>
              <button
                type="button"
                className="mybtn"
                onClick={() =>
                  api('/auth/logout', { method: 'POST' })
                    .then(() => (setAskOut(false), setMe(null), toast('로그아웃했어유')))
                    .catch((e) => toast(e.message))
                }
              >
                로그아웃
              </button>
              <button type="button" className="x" onClick={() => setAskOut(false)}>
                취소
              </button>
            </div>
          </div>
        </>
      ) : (
        <>
          <button type="button" className="myback" onClick={() => go('home')}>
            ‹ 마이페이지
          </button>
          <h2 className="mytitle">{TITLE[view]}</h2>
          {view === 'taste' && <TasteDetail me={me} onPref={() => go('pref')} />}
          {view === 'favorites' && <NopoList kind="favorites" toast={toast} openDetail={openDetail} empty="아직 저장한 노포가 없어유. 추천 카드의 ♡를 눌러 보세요." />}
          {view === 'courses' && <SavedCourses openDetail={openDetail} />}
          {view === 'visited' && <NopoList kind="cards" toast={toast} openDetail={openDetail} empty="도감에서 사진과 후기를 올리면 여기에 모여유." book />}
          {view === 'history' && <HistoryList toast={toast} openDetail={openDetail} />}
          {view === 'pref' && <PrefForm toast={toast} />}
          {view === 'profile' && <ProfileForm toast={toast} />}
          {view === 'faq' && <Faq />}
          {view === 'about' && <About />}
          {view === 'account' && <Account toast={toast} />}
        </>
      )}
    </div>
  )
}

function Avatar({ me, big }) {
  return me.avatar_url ? (
    <img className={`myav${big ? ' big' : ''}`} src={me.avatar_url} alt="프로필 사진" />
  ) : (
    <span className={`myav${big ? ' big' : ''}`}>{(me.nickname || '노')[0]}</span>
  )
}

function Row({ cat, go, n }) {
  const c = CATS.find((x) => x.key === cat)
  return (
    <button type="button" className="myline" onClick={() => go(cat)}>
      <Ico d={c.icon} />
      <span>
        {c.label}
        {c.sub && <small>{c.sub}</small>}
      </span>
      {n != null && <em>{n}</em>}
      <b>›</b>
    </button>
  )
}

function Bars({ list, n }) {
  const max = Math.max(1, ...list.map((t) => t.score))
  return (
    <div className="mybars">
      {list.slice(0, n).map((t) => (
        <div key={t.tag}>
          <span>#{t.tag}</span>
          <i style={{ '--w': `${Math.round((t.score / max) * 100)}%` }} />
          <em>{t.score}점</em>
        </div>
      ))}
    </div>
  )
}

function TasteDetail({ me, onPref }) {
  const t = me.taste
  const b = t.based_on
  return (
    <>
      <div className="mytaste solo">
        <span className="lab">
          찜 {b.favorites} · 다녀온 곳 {b.visited} · 고른 태그 {b.pref_tags}로 계산
        </span>
        <span className="me">{t.label}</span>
        {t.tags.length > 0 ? <Bars list={t.tags} n={12} /> : <p className="mynote">노포를 찜하거나 취향 설정에서 태그를 고르면 채워져유.</p>}
      </div>
      {t.areas.length > 0 && (
        <div className="mybox">
          <p className="myh">자주 보는 동네</p>
          <div className="mychips">
            {t.areas.map((a) => (
              <span key={a.tag} className="on">
                #{a.tag}
              </span>
            ))}
          </div>
        </div>
      )}
      <div className="mybox">
        <p className="myh">추천할 때 먼저 보는 순서</p>
        <p className="mynote">
          {me.pref.priority.map((p, i) => `${i + 1}. ${PRIO[p]}`).join('  ›  ')}
          <br />
          조건이 다 맞는 노포가 없으면 이 순서대로 일부만 맞는 곳을 골라유.
        </p>
      </div>
      <p className="mynote">점수: 찜·다녀온 곳 2점, 취향 설정에서 고른 태그 3점</p>
      <button type="button" className="mybtn" onClick={onPref}>
        취향 설정 바꾸기
      </button>
    </>
  )
}

function useLoad(path) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const reload = () =>
    api(path)
      .then(setData)
      .catch((e) => setErr(e.message))
  useEffect(() => {
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path])
  return [data, setData, err, reload]
}

function NopoRow({ n, onOpen, onHeart, onUnreview }) {
  const [sure, setSure] = useState(false) // 후기 삭제를 한 번 눌러 다시 묻는 중인지
  return (
    <div className={`myrow${onOpen ? ' tap' : ''}`}>
      <div className={`th t-${tier(n.years)}`}>
        {n.license_year}
        <small>{tier(n.years)}</small>
      </div>
      <div className="bd">
        <b>{onOpen ? <button type="button" className="nmb" onClick={onOpen}>{n.name}</button> : n.name}</b>
        <small>
          {n.district} {n.dong} · {n.category} · {n.years}년째
        </small>
        <div>
          {n.tags.slice(0, 3).map((t) => (
            <span key={t} className="tg">
              #{t}
            </span>
          ))}
        </div>
      </div>
      <div className="side">
        <button type="button" className={`heart${n.saved ? ' on' : ''}`} onClick={() => onHeart(n)} aria-label="찜">
          {n.saved ? '♥' : '♡'} <i>{n.likes}</i>
        </button>
        {/* 후기는 도감 카드를 받을 때만 쓴다. 여기서는 지우기만 한다 */}
        {n.reviewed && (
          <button type="button" className="visit" onBlur={() => setSure(false)} onClick={() => (sure ? onUnreview(n) : setSure(true))}>
            {sure ? '정말 지울까유?' : '후기 삭제'}
          </button>
        )}
      </div>
    </div>
  )
}

function NopoList({ kind, toast, empty, book, openDetail }) {
  const { list: all } = useNopo() // 상세 창에는 노포 목록의 전체 정보가 필요하다
  const { me, refreshMe } = useMe()
  const [list, setList, err] = useLoad(`/${kind}`)
  // 상세 창에서 하트를 누르면 뒤에 있는 이 목록의 하트도 같이 바뀐다 (예시 화면의 가짜 사용자 id 0 은 빼고)
  useEffect(() => {
    if (me?.id) return onLike((id, v) => setList((l) => l?.map((x) => (x.id === id ? { ...x, ...v } : x))))
  }, [me?.id, setList])
  if (err) return <p className="mynote">{err}</p>
  if (!list) return <p className="mynote">불러오는 중…</p>

  async function heart(n) {
    const saved = !n.saved
    try {
      const { likes } = await api(`/favorites/${n.id}`, { method: saved ? 'POST' : 'DELETE' })
      setList((l) => l.map((x) => (x.id === n.id ? { ...x, saved, likes } : x)))
      setLike(n.id, { likes, saved })
      refreshMe()
    } catch (e) {
      toast(e.message)
    }
  }

  async function unreview(n) {
    try {
      await api(`/reviews/${n.id}`, { method: 'DELETE' })
      setList((l) => l.map((x) => (x.id === n.id ? { ...x, reviewed: false } : x)))
      toast('후기를 삭제했어유')
    } catch (e) {
      toast(e.message)
    }
  }

  const counts = { 일반: 0, 희귀: 0, 전설: 0 }
  list.forEach((n) => (counts[tier(n.years)] += 1))
  return (
    <>
      {book && (
        <div className="mygrades">
          {Object.entries(counts).map(([k, v]) => (
            <div key={k} className={`t-${k}`}>
              <b>{v}</b>
              <small>{k}</small>
            </div>
          ))}
        </div>
      )}
      {list.length === 0 ? (
        <p className="mynote">{empty}</p>
      ) : (
        <div className="mybox list">
          {list.map((n) => (
            <NopoRow key={n.id} n={n} onOpen={openDetail && all?.some((x) => x.id === n.id) && (() => openDetail(all.find((x) => x.id === n.id)))} onHeart={heart} onUnreview={unreview} />
          ))}
        </div>
      )}
    </>
  )
}

function HistoryList({ toast, openDetail }) {
  const { list: all } = useNopo() // 상세 창에는 노포 목록의 전체 정보가 필요하다
  const full = (n) => openDetail && all?.find((x) => x.id === n.id)
  const { refreshMe } = useMe()
  const [list, setList, err] = useLoad('/me/history')
  const [ask, setAsk] = useState(false) // '모두 지우기' 확인 창
  if (err) return <p className="mynote">{err}</p>
  if (!list) return <p className="mynote">불러오는 중…</p>

  async function remove(id) {
    try {
      await api(`/me/history${id ? `?id=${id}` : ''}`, { method: 'DELETE' })
      setList((l) => (id ? l.filter((h) => h.id !== id) : []))
      refreshMe()
    } catch (e) {
      toast(e.message)
    }
  }

  if (list.length === 0) return <p className="mynote">아직 추천받은 기록이 없어유. 채팅에서 추천을 받으면 여기에 남아유.</p>
  return (
    <>
      {list.map((h, i) => (
        <div key={h.id} className="myrcpt">
          <div className="d">
            <span>No.{String(list.length - i).padStart(4, '0')}</span>
            <span>{when(h.created_at)}</span>
          </div>
          <p className="q">{h.asked}</p>
          <ol>
            {h.nopo.map((n, j) => (
              <li key={n.id}>
                <b>
                  {j + 1}. {full(n) ? <button type="button" className="nmb" onClick={() => openDetail(full(n))}>{n.name}</button> : n.name}
                </b>
                <span>
                  {n.district} · ♥{n.likes}
                </span>
              </li>
            ))}
          </ol>
          <button type="button" className="del" onClick={() => remove(h.id)}>
            지우기
          </button>
        </div>
      ))}
      <button type="button" className="mybtn line" onClick={() => setAsk(true)}>
        기록 모두 지우기
      </button>
      <div className={`sheet${ask ? ' on' : ''}`} onClick={(e) => e.target === e.currentTarget && setAsk(false)}>
        <div className="box" role="dialog" aria-modal="true" aria-labelledby="clear-title">
          <h3 id="clear-title">기록을 모두 지울까유?</h3>
          <p>추천받은 기록 {list.length}개가 지워지고 되돌릴 수 없어유.</p>
          <button type="button" className="mybtn" onClick={() => (setAsk(false), remove(null))}>
            모두 지우기
          </button>
          <button type="button" className="x" onClick={() => setAsk(false)}>
            취소
          </button>
        </div>
      </div>
    </>
  )
}

// 취향 설정의 분야. 여기 없는 태그(나중에 DB 에 생긴 것)는 '그 밖에'로 간다
const TAG_GROUPS = {
  맛: '뜨끈한국물 맑은국물 얼큰한국물 매콤한 시원한 든든한한상 보양식 해장',
  '국·탕': '국밥 찌개백반 백숙삼계탕 순대 설렁탕곰탕 추어탕 해장국 감자탕 보신탕',
  '면·분식': '칼국수 짜장짬뽕 냉면 국수 만두 분식 이북식 빵과자 돈가스경양식 비빔밥',
  '고기·해물': '삼겹살 갈비 소고기 닭갈비닭볶음 오리 두루치기 곱창막창 족발보쌈 치킨통닭 회 아귀해물찜 낙지쭈꾸미 생선구이 복어',
  분위기: '넓은가게 작은가게 문화유산옆 시장통 골목안 대전명물 백년가게 한우물 2층숨은집 지하노포',
  '이럴 때': '반주하기좋은 술한잔 전막걸리 늦게까지 가성비 온통대전',
}
const AREA_GROUPS = {
  중구: '성심당근처 야구장근처 중앙로역근처 중구청역근처 서대전네거리역근처 오룡역근처',
  동구: '대전역근처 복합터미널근처 대동역근처 신흥역근처 판암역근처',
  서구: '용문역근처 도마시장근처 배재대근처',
  유성구: '유성온천근처 구암역근처 충남대근처',
  대덕구: '신탄진역근처 중리시장근처',
}

// 분야를 누르면 그 분야 것만 보인다. 고른 것은 위에 모아 두고, 누르면 빠진다
function GroupPick({ groups, opts, picked, onPick, name }) {
  const all = opts.map((o) => o.tag)
  const list = Object.entries(groups).map(([g, s]) => [g, s.split(' ').filter((t) => all.includes(t))])
  const rest = all.filter((t) => !list.some(([, ts]) => ts.includes(t)))
  if (rest.length) list.push(['그 밖에', rest])
  const [at, setAt] = useState(0)
  return (
    <>
      {picked.length > 0 && (
        <div className="mychips mine">
          {picked.map((t) => (
            <button key={t} type="button" className="on" aria-label={`${name(t)} 빼기`} onClick={() => onPick(t)}>
              {name(t)} <i>×</i>
            </button>
          ))}
        </div>
      )}
      <div className="seg three">
        {list.map(([g, ts], i) => {
          const n = ts.filter((t) => picked.includes(t)).length
          return (
            <button key={g} type="button" className={i === at ? 'on' : ''} aria-pressed={i === at} onClick={() => setAt(i)}>
              {g}
              {n > 0 && <em>{n}</em>}
            </button>
          )
        })}
      </div>
      <div className="mychips">
        {list[at][1].map((t) => (
          <button key={t} type="button" className={picked.includes(t) ? 'on' : ''} aria-pressed={picked.includes(t)} onClick={() => onPick(t)}>
            {name(t)}
          </button>
        ))}
      </div>
    </>
  )
}

function PrefForm({ toast }) {
  const { me, refreshMe } = useMe()
  const [opts, , err] = useLoad('/me/pref/options')
  // 저장한 취향이 없으면 '나의 노포 취향'에 보이는 것(찜·다녀온 곳으로 계산)을 미리 골라 둔다. "취향 저장"을 눌러야 저장된다
  const guess = !me.pref.tags.length && !me.pref.areas.length
  const [tags, setTags] = useState(guess ? me.taste.tags.slice(0, 10).map((t) => t.tag) : me.pref.tags)
  const [areas, setAreas] = useState(guess ? me.taste.areas.map((t) => t.tag) : me.pref.areas)
  const [prio, setPrio] = useState(me.pref.priority)
  const [busy, setBusy] = useState(false)
  if (err) return <p className="mynote">{err}</p>
  if (!opts) return <p className="mynote">불러오는 중…</p>

  const pick = (list, set, t, max) => {
    if (list.includes(t)) set(list.filter((x) => x !== t))
    else if (list.length >= max) toast(`${max}개까지 고를 수 있어유`)
    else set([...list, t])
  }
  async function save() {
    setBusy(true)
    try {
      await api('/me/pref', { method: 'PUT', body: { tags, areas, priority: prio } })
      await refreshMe()
      toast('취향을 저장했어유')
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="mybox">
        <p className="myh">
          좋아하는 것 <small>{tags.length}/10</small>
        </p>
        {guess && me.taste.tags.length > 0 && <p className="mynote">찜한 집·다녀온 집을 보고 미리 골라 뒀어유. 눌러서 바꾸고 저장해 줘유.</p>}
        <GroupPick groups={TAG_GROUPS} opts={opts.tags} picked={tags} onPick={(t) => pick(tags, setTags, t, 10)} name={(t) => `#${t}`} />
      </div>
      <div className="mybox">
        <p className="myh">
          자주 가는 동네 <small>{areas.length}/5</small>
        </p>
        <p className="mynote">고른 동네 근처 노포를 먼저 추천해유.</p>
        <GroupPick groups={AREA_GROUPS} opts={opts.areas} picked={areas} onPick={(t) => pick(areas, setAreas, t, 5)} name={(t) => t.replace('근처', '')} />
      </div>
      <div className="mybox">
        <p className="myh">조건이 다 안 맞을 때 먼저 볼 것</p>
        <p className="mynote">1번부터 차례로 봐유.</p>
        <ol className="myprio">
          {prio.map((p, i) => (
            <li key={p}>
              <b>{i + 1}</b> {PRIO[p]}
              {i > 0 && (
                <button type="button" aria-label={`${PRIO[p]} 1번으로`} onClick={() => setPrio([p, ...prio.filter((x) => x !== p)])}>
                  1번으로
                </button>
              )}
            </li>
          ))}
        </ol>
      </div>
      <button type="button" className="mybtn" disabled={busy} onClick={save}>
        {busy ? '저장 중…' : '취향 저장'}
      </button>
    </>
  )
}

function ProfileForm({ toast }) {
  const { me, setMe } = useMe()
  const [nick, setNick] = useState(me.nickname || '')
  const [busy, setBusy] = useState(false)
  const file = useRef(null)

  async function run(fn, done) {
    setBusy(true)
    try {
      setMe(await fn())
      toast(done)
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy(false)
    }
  }
  async function upload(e) {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    run(async () => {
      const form = new FormData()
      form.append('file', await shrinkImage(f), 'avatar.jpg')
      return api('/me/avatar', { method: 'PUT', form })
    }, '프로필 사진을 바꿨어유')
  }

  return (
    <>
      <div className="mybox center">
        <Avatar me={me} big />
        <div className="row2">
          <button type="button" className="mybtn small" disabled={busy} onClick={() => file.current?.click()}>
            사진 바꾸기
          </button>
          {me.avatar_url && (
            <button type="button" className="mybtn small line" disabled={busy} onClick={() => run(() => api('/me/avatar', { method: 'DELETE' }), '사진을 지웠어유')}>
              사진 지우기
            </button>
          )}
        </div>
        <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={upload} />
        <p className="mynote">사진은 256px로 줄여서 저장해유. 탈퇴하면 바로 지워져유.</p>
      </div>
      <div className="mybox">
        <p className="myh">
          닉네임 <small>{nick.trim().length}/20</small>
        </p>
        <input className="myin" value={nick} maxLength={20} onChange={(e) => setNick(e.target.value)} placeholder="닉네임" />
        <button
          type="button"
          className="mybtn"
          disabled={busy || !nick.trim() || nick.trim() === me.nickname}
          onClick={() => run(() => api('/me', { method: 'PATCH', body: { nickname: nick.trim() } }), '닉네임을 바꿨어유')}
        >
          닉네임 저장
        </button>
      </div>
    </>
  )
}

function Account({ toast }) {
  const { me, setMe } = useMe()
  const [ask, setAsk] = useState(false)
  async function out(path, method, done) {
    try {
      await api(path, { method })
      setMe(null)
      toast(done)
    } catch (e) {
      toast(e.message)
    }
  }
  return (
    <div className="mybox menu">
      <p>
        로그인: <b>{{ kakao: '카카오', naver: '네이버', google: '구글' }[me.provider]}</b> · 가입 {me.joined}
      </p>
      <a href="/privacy/" target="_blank" rel="noopener">
        개인정보처리방침 <small>›</small>
      </a>
      {!ask ? (
        <button type="button" className="danger" onClick={() => setAsk(true)}>
          회원 탈퇴 · 내 데이터 삭제 <small>›</small>
        </button>
      ) : (
        <div className="warn">
          <p>탈퇴하면 닉네임·사진·취향·추천 기록·찜·저장한 코스·도감이 모두 지워지고 되돌릴 수 없어요.</p>
          <p>
            <b>작성한 후기는 탈퇴해도 자동으로 삭제되지 않아요.</b> ‘탈퇴한 사용자’ 이름으로 남고, 탈퇴한 뒤에는 직접 지울 수 없어요.
            삭제를 원하면 마이페이지의 ‘다녀온 곳’에서 후기를 먼저 지운 뒤 탈퇴해 주세요.
          </p>
          <div className="row2">
            <button type="button" className="mybtn small danger" onClick={() => out('/me', 'DELETE', '탈퇴했어유. 그동안 고마웠어유')}>
              탈퇴하기
            </button>
            <button type="button" className="mybtn small line" onClick={() => setAsk(false)}>
              취소
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
