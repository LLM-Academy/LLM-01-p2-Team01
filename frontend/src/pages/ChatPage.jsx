// 챗봇 "물어봐유" (기획서 5-1, 5-2). 화면 모양과 흐름은 1차 시연 프로토타입과 같고,
// 알아듣기·질문·추천은 서버(/api/chat)가 한다. 대화 상태(state)는 서버가 주는 그대로 다음 요청에 돌려준다.
import { useEffect, useRef, useState } from 'react'
import CardRow from '../components/CardRow.jsx'
import Ico from '../components/Ico.jsx'
import NopoCard from '../components/NopoCard.jsx'
import { CourseSwipe } from '../components/Course.jsx'
import { LMK, avatar, buildCourses, distFrom, fmtDist, getForecast } from '../lib/shared.js'
import { api, conditionLine, useMe } from '../lib/me.js'
import { parseGame } from '../lib/time.js'

const SAY = {
  first: '오늘은 어떤 노포를 찾아유?\n가고 싶은 동네, 먹고 싶은 거, 누구랑 가는지 아는 것만 말해 줘유.',
  afterChat: '멀거나 별로면 편하게 말해 줘유. 코스도 원하면 "코스"라고 해 줘유.',
  error: '잠깐 문제가 생겼어유. 조금 있다 다시 해 봐유.',
}
// 답하는 방식 이름
const MODE = { choice: '보기에서 고르기', chat: '직접 글로 쓰기' }
const FIRST_EXAMPLES = [
  '대전역에서 출발, 해장할 국밥',
  '성심당 들렀다가 걸어갈 수 있는 국숫집',
  '6시 반 경기 전에 볼파크 근처 노포',
  '둔산동에서 엄마랑 조용한 저녁',
]
// 입력창 예시 문장: 여러 개를 돌아가며 보여 준다
const PH = {
  first: ['대전역 도착인데 뜨끈한 거', '성심당 빵 사고 걸어갈 만한 데', '야구 보기 전에 배 채울 곳', '엄마랑 조용히 밥 먹을 데', '비 오는데 칼국수 땡겨', '혼자 소주 한잔할 노포'],
  area: ['둔산이나 갈마', '유성 쪽', '대전역 근처', '은행동', '아무 데나 괜찮아'],
  food: ['뜨끈한 국밥', '칼국수', '두루치기', '냉면', '고기 구워 먹을 데', '아무거나 괜찮아'],
  walk: ['15분 정도', '많이 걷기 싫어', '30분까진 괜찮아', '가까울수록 좋아'],
  with: ['엄마랑', '혼자', '친구들이랑', '회사 사람들이랑', '애인이랑'],
  mood: ['골목 안쪽', '시장 안', '아무 데나'],
  years: ['50년 넘은 데', '상관없어'],
  priority: ['거리', '가격', '위생', '메뉴', '업력', '분위기'],
  result: ['첫 번째 좀 멀다', '국물 말고 다른 거', '다른 데 보여 줘', '더 싼 데 없어?', '코스도 짜 줘'],
  choice: ['보기를 고르거나 직접 써도 돼유'],
}
// "뭐가 제일 중요해유?"로 줄 세운 카드의 제목
const PRIO_LABEL = {
  distance: '거리가', price: '가격이', hygiene: '위생이', menu: '메뉴가', years: '업력이', mood: '분위기가',
}
// "menu+mood" → "메뉴·분위기가"
const prioLabel = (p) => p.split('+').map((k, i, a) => (i < a.length - 1 ? PRIO_LABEL[k].slice(0, -1) : PRIO_LABEL[k])).join('·')
// 코스를 본 뒤 "시청역에서 출발"은 노포를 다시 찾는 말이 아니라 코스의 출발지다
const DEPARTS = /출발|(에서|부터)\s*(시작|걸어갈|갈\s*(거|게|래))/
const WANTS_NOPO = /추천|다른|말고|먹|맛집|노포/

function newSessionId() {
  return crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
}

let uid = 0
const E = (k, props = {}) => ({ id: ++uid, k, ...props })

// 서버 질문 "대전역 근처에 노포가 14곳 있어유. 뭐가 땡겨유?" → 요약과 질문으로 나눠 질문을 굵게
// ── 언제 가는지 (머리 카드의 날짜·시간 설정) ──
// 서버 state.when 과 같은 모양: { date: 'YYYY-MM-DD', min: 분 | null(종일), label }
const DOW = '일월화수목금토'
const pad = (n) => String(n).padStart(2, '0')
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const hhmm = (m) => `${Math.floor(m / 60)}:${pad(m % 60)}`
function whenOf(dateStr, min) {
  const d = new Date(`${dateStr}T00:00:00`)
  const today = dateStr === isoDay(new Date())
  const day = today ? '오늘' : `${d.getMonth() + 1}/${d.getDate()}(${DOW[d.getDay()]})`
  return { date: dateStr, min, label: min == null ? day : `${day} ${hhmm(min)}` }
}
// 서버 규칙(parse_when)이 그대로 알아듣는 문장. 오전 시각은 '오전'을 붙여야 저녁으로 안 읽는다
function whenSentence(w) {
  if (w.label === '지금') return '지금 바로 갈래유'
  const [, mo, da] = w.date.split('-').map(Number)
  if (w.min == null) return `${mo}월 ${da}일에 갈래유`
  const h = Math.floor(w.min / 60)
  return `${mo}월 ${da}일 ${h < 12 ? '오전 ' : ''}${h}시${w.min % 60 ? ` ${w.min % 60}분` : ''}에 갈래유`
}
const DAY_OPTIONS = Array.from({ length: 14 }, (_, i) => {
  const d = new Date()
  d.setDate(d.getDate() + i)
  const s = isoDay(d)
  return [s, i === 0 ? `오늘 ${d.getMonth() + 1}/${d.getDate()}(${DOW[d.getDay()]})` : whenOf(s, null).label]
}) // 예보가 16일치라 2주 안에서만 고른다
const TIME_OPTIONS = Array.from({ length: 108 }, (_, i) => 360 + i * 10) // 6:00 ~ 23:50, 10분 단위

// 오늘이면 이미 지난 시간은 빼고 보여 준다. 오늘 남은 시간이 없으면 날짜도 내일부터
function timesFor(day) {
  const n = new Date()
  if (day !== isoDay(n)) return TIME_OPTIONS
  return TIME_OPTIONS.filter((m) => m > n.getHours() * 60 + n.getMinutes())
}

// 드르륵 돌려 고르는 휠 (3줄이 보이고 가운데 줄이 고른 값, 한 칸씩 멈춘다). items: [[값, 글자]]
const ROW = 30
function Wheel({ items, value, onChange, label }) {
  const ref = useRef(null)
  const timer = useRef(0)
  const idx = Math.max(0, items.findIndex(([v]) => v === value))
  const pick = (i) => onChange(items[Math.min(items.length - 1, Math.max(0, i))][0])
  useEffect(() => {
    const el = ref.current
    if (el && Math.round(el.scrollTop / ROW) !== idx) el.scrollTop = idx * ROW // 부드럽게 굴리면 손으로 돌리는 것과 겹쳐서 바로 옮긴다
  }, [idx, items.length])
  return (
    <div
      className="wheel"
      ref={ref}
      role="listbox"
      aria-label={label}
      tabIndex={0}
      onScroll={(e) => {
        const el = e.currentTarget
        clearTimeout(timer.current)
        timer.current = setTimeout(() => {
          const i = Math.round(el.scrollTop / ROW)
          if (i !== idx) pick(i)
        }, 120)
      }}
      onKeyDown={(e) => {
        const d = { ArrowDown: 1, ArrowUp: -1 }[e.key]
        if (d) {
          e.preventDefault()
          pick(idx + d)
        }
      }}
    >
      {items.map(([v, l], i) => (
        <div key={v} role="option" aria-selected={i === idx} className={i === idx ? 'on' : ''} onClick={() => pick(i)}>
          {l}
        </div>
      ))}
    </div>
  )
}

function WhenPicker({ value, onPick, onClose }) {
  const days = DAY_OPTIONS.filter(([v]) => timesFor(v).length)
  const [day, setDay] = useState(value && value.label !== '지금' && days.some(([v]) => v === value.date) ? value.date : days[0][0])
  const fit = (d, m) => (m === '' || timesFor(d).includes(Number(m)) ? m : String(timesFor(d)[0])) // 고른 시간이 지났으면 가장 가까운 다음 시간으로
  const [min, setMin] = useState(() => fit(day, value && value.label !== '지금' ? (value.min == null ? '' : String(value.min)) : '720'))
  const times = timesFor(day)
  const hour = min === '' ? '' : Math.floor(min / 60) // '' 이면 종일
  return (
    <div className="when-pick" role="dialog" aria-label="가는 날짜와 시간">
      <div className="when-hd">
        <b>언제 가셔유?</b>
        <p>그날 문 여는 집만, 그날 날씨에 맞춰 골라 드려유.</p>
      </div>
      <div className="wheels">
        <Wheel label="날짜" items={days} value={day} onChange={(d) => { setDay(d); setMin((m) => fit(d, m)) }} />
        <Wheel
          label="시"
          items={[['', '종일'], ...[...new Set(times.map((m) => Math.floor(m / 60)))].map((h) => [h, `${pad(h)}시`])]}
          value={hour}
          onChange={(h) => setMin((m) => (h === '' ? '' : fit(day, String(h * 60 + (m % 60)))))}
        />
        <Wheel
          label="분"
          items={hour === '' ? [['', '–']] : times.filter((m) => Math.floor(m / 60) === hour).map((m) => [String(m), `${pad(m % 60)}분`])}
          value={min}
          onChange={(v) => setMin((m) => (m === '' ? m : fit(day, String(Math.floor(m / 60) * 60 + (v % 60)))))}
        />
      </div>
      <div className="when-act">
        <button type="button" className="ok" onClick={() => onPick(whenOf(day, min === '' ? null : Number(min)))}>확인</button>
        <button type="button" className="x" onClick={onClose} aria-label="닫기">✕</button>
      </div>
    </div>
  )
}

function splitQuestion(text) {
  const i = text.lastIndexOf('. ')
  return i < 0 ? ['', text] : [text.slice(0, i + 1), text.slice(i + 2)]
}

function itemDistance(item) {
  if (item.walk_min == null || !item.distance_from) return null
  return fmtDist({ from: item.distance_from.name, m: item.distance_m, min: item.walk_min })
}

// 홈 화면 배경 위에 겹쳐서 그려진다 (HomePage). onHome: 대화를 접고 날씨 수달 화면으로 돌아가기
// 추천 결과 아래 버튼: 같은 조건으로 다음 세 곳 / 지난 대화는 두고 처음부터 새로
const MORE = '다른 데 보여 줘' // 서버가 이미 아는 말: 본 집은 빼고 다음 후보를 준다
const NEXT = [{ label: '더 추천받기', send: MORE }, { label: '다른 동네에서 찾기', send: '다른 동네에서 찾기' }]
const say = (l) => ({ label: l, send: l })
const FIRST_CHIPS = { ex: true, list: FIRST_EXAMPLES.map(say) }

// 서버 답에 딸린 보기 (없으면 null)
function chipsOf(data) {
  if (data.type === 'result') return { ex: true, list: [...(data.examples || []).filter((l) => l !== MORE).map(say), ...NEXT] }
  if (data.options?.length) return { list: data.options.map((o) => ({ label: o.label, id: o.id, count: o.count })) }
  return data.examples?.length ? { ex: true, list: data.examples.map(say) } : null
}

export default function ChatPage({ needLogin, openDetail, toast, onHome }) {
  const { me } = useMe()
  const [entries, setEntries] = useState(() => [E('hero'), E('mode')])
  const [mode, setMode] = useState(null) // 'choice' 골라서 | 'chat' 말로
  const [state, setState] = useState(null)
  const [phase, setPhase] = useState('mode') // 입력창 예시 문장 고르기용
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [lastItems, setLastItems] = useState([])
  const [courseFrom, setCourseFrom] = useState(null) // 코스를 보고 말한 출발지 { name, lat, lng }
  const [tick, setTick] = useState(0)
  const [whenPick, setWhenPick] = useState(null) // 머리 카드에서 고른 날짜·시간 (다음 요청에 실어 보냄)
  const [whenOpen, setWhenOpen] = useState(false)
  const sessionId = useRef(newSessionId())
  const lastChips = useRef(null) // 마지막 답에 딸린 보기. 쓰다가 "고르기"로 바꾸면 바로 보여 준다
  const gen = useRef(0) // "처음부터 다시"를 누르면 올라간다. 그 전에 기다리던 답은 버린다
  const game = useRef(null) // 손님이 말한 경기 시각(분). 있으면 카드에 "시간 계산" 줄을 더한다
  const msgs = useRef(null)
  const inputRef = useRef(null)

  const scrollTo = useRef(null) // 추천·코스가 나오면 맨 아래가 아니라 이 줄(첫머리)이 위에 오게 한다

  useEffect(() => {
    const el = msgs.current
    if (!el) return
    const id = scrollTo.current
    scrollTo.current = null
    requestAnimationFrame(() => {
      const target = id != null && el.querySelector(`[data-eid="${id}"]`)
      el.scrollTop = target ? target.offsetTop - el.offsetTop - 8 : el.scrollHeight
    })
  }, [entries])

  // 입력창 예시 문장 돌리기
  useEffect(() => void getForecast(), []) // 첫마디를 보낼 때 기다리지 않게 미리 받는다
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 2600)
    return () => clearInterval(t)
  }, [])
  const phList = PH[phase] || ['편하게 말해 줘유']
  const ph = phList[tick % phList.length]

  const push = (...xs) => setEntries((prev) => [...prev, ...xs])
  // 새로 말하면 앞의 보기를 지나간 것으로 두고 누른 보기를 표시한다. before 는 답하기 직전의 대화 상태 (rewind 가 쓴다)
  const lockChips = (pickedId) => {
    const before = { state, mode, whenPick, lastItems, game: game.current, chips: lastChips.current }
    setEntries((prev) => prev.map((e) => (e.k === 'chips' && !e.used ? { ...e, used: true, before, pick: e.id === pickedId?.entry ? pickedId.i : e.pick } : e)))
  }

  // 지나간 보기에서 다른 것을 누르면 그 질문으로 돌아간다: 뒤의 대화를 지우고, 상태를 되돌린 다음 새로 고른 것으로 답한다
  const [redo, setRedo] = useState(null)
  function rewind(entry, i) {
    const b = entry.before
    setState(b.state)
    setMode(b.mode)
    setWhenPick(b.whenPick)
    setLastItems(b.lastItems)
    game.current = b.game
    lastChips.current = b.chips
    setEntries((prev) => [...prev.slice(0, prev.findIndex((e) => e.id === entry.id)), { ...entry, used: false, pick: undefined }])
    setRedo({ entry: { ...entry, used: false }, i })
  }
  useEffect(() => {
    if (!redo) return
    setRedo(null)
    pickChip(redo.entry, redo.i, redo.entry.list[redo.i]) // 되돌린 상태로 다시 그려진 뒤라 새 state 로 묻는다
  }, [redo])

  const think = (fn, ms = 420) => {
    const g = gen.current
    setBusy(true)
    push(E('typing'))
    setTimeout(() => {
      if (g !== gen.current) return
      setEntries((prev) => prev.filter((e) => e.k !== 'typing'))
      setBusy(false)
      fn()
    }, ms)
  }

  function chooseMode(m) {
    setMode(m)
    setEntries((prev) => prev.map((e) => (e.k === 'mode' && !e.used ? { ...e, used: true, pick: m } : e)))
    // 고른 버튼만 눌린 모양으로 남기고, 같은 말을 내 말풍선으로 또 보내지 않는다
    think(() => {
      push(E('bot', { text: SAY.first }))
      if (m === 'choice') push(E('chips', FIRST_CHIPS))
      setPhase('first')
      inputRef.current?.focus()
    }, 300)
  }

  // 대화 도중에 방식 바꾸기: 하던 대화는 그대로 두고, 고르기로 바꾸면 방금 질문의 보기를 바로 보여 준다
  function switchMode(m) {
    if (m === mode || busy) return
    setMode(m)
    lockChips(null)
    push(
      E('me', { text: MODE[m] }),
      E('bot', { text: m === 'choice' ? '알겠어유. 아래에서 골라 봐유.' : '알겠어유. 이제 편하게 글로 써 줘유.' }),
    )
    if (m === 'choice') {
      push(E('chips', lastChips.current || FIRST_CHIPS))
      setPhase('choice')
    } else {
      setPhase(state?.pending || (lastItems.length ? 'result' : 'first'))
      inputRef.current?.focus()
    }
  }

  function restart() {
    gen.current += 1
    game.current = null
    setBusy(false)
    setInput('')
    setState(null)
    setLastItems([])
    setCourseFrom(null)
    lastChips.current = null
    setMode(null)
    setPhase('mode')
    sessionId.current = newSessionId()
    setEntries([E('hero'), E('mode')])
  }

  function showResponse(data, curMode) {
    const out = []
    const chips = chipsOf(data)
    if (chips) lastChips.current = chips // 보기 없는 답(거절·안내)이면 앞 질문의 보기를 그대로 둔다
    if (data.type === 'question') {
      const [summary, q] = splitQuestion(data.message)
      out.push(E('bot', { text: summary, q }))
      out.push(E('cnt', { text: `질문 ${data.state?.question_count ?? 1} / 최대 4${data.left ? ` · ${data.left}곳 남음, 3곳 이하면 바로 추천해유` : ''}` }))
      if (curMode === 'choice' && chips) out.push(E('chips', chips))
      setPhase(curMode === 'choice' && chips ? 'choice' : data.state?.pending || 'first')
    } else if (data.type === 'result') {
      out.push(E('bot', { text: data.message }))
      if (data.when_note) out.push(E('bot', { text: data.when_note }))
      if (data.widened_note) out.push(E('bot', { text: data.widened_note }))
      const prio = data.state?.phase === 'priority' ? data.state.priority : null
      out.push(E('cards', { items: data.items, prio, game: game.current }))
      if (!me && !entries.some((e) => e.k === 'login')) out.push(E('login')) // 한 대화에 한 번만
      setLastItems(data.items)
      scrollTo.current = out[0].id
      if (curMode === 'choice') {
        out.push(E('chips', chips))
        out.push(E('cta', { items: data.items }))
      } else {
        out.push(E('bot', { text: SAY.afterChat }))
        out.push(E('chips', { ex: true, list: NEXT }))
      }
      setPhase('result')
    } else if (data.type === 'priority') {
      out.push(E('bot', { text: data.message }))
      if (curMode === 'choice' && chips) out.push(E('chips', chips))
      setPhase('priority')
    } else {
      out.push(E('bot', { text: data.message }))
      if (curMode === 'choice' && chips) out.push(E('chips', chips))
    }
    push(...out)
  }

  // start: 코스를 본 뒤 말한 출발지면 { nopo }. nopo 가 없으면 어느 집으로 짤지 이어서 묻는다
  async function ask(text, optionId = null, start = null) {
    // 말하기 전에 방식을 안 골랐으면 "보기에서 고르기"로 시작 (프로토타입과 같음)
    let curMode = mode
    if (!curMode) {
      curMode = 'choice'
      setMode('choice')
      setEntries((prev) => prev.map((e) => (e.k === 'mode' && !e.used ? { ...e, used: true, pick: 'choice' } : e)))
    }
    const g = gen.current
    const said = parseGame(text)
    if (said != null) game.current = said
    push(E('me', { text }))
    // "거기서 2차 갈 데": 서버는 "거기"가 어느 집인지 몰라서 앞에서 짚은 집 이름으로 바꿔 보낸다
    const there = /2\s*차|이차/.test(text) && !/오래/.test(text) && saidItem(text)?.nopo.name
    const message = there ? text.replace(/거기|그\s*(집|가게)/, there) : text
    setBusy(true)
    push(E('typing'))
    const started = Date.now()
    let data = null
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId.current, mode: curMode, message, option_id: optionId, course_start: !!start,
          // 머리 카드에서 고른 날짜는 대화 상태에 넣어 보낸다. 그러면 서버가 "언제 가셔유?"를 다시 묻지 않는다
          state: whenPick ? { ...(state || {}), when: whenPick, when_said: false } : state,
          forecast: await getForecast(),
        }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      data = await res.json()
    } catch {
      data = null
    }
    // 너무 빨리 답하면 어색해서 조금 기다린다
    await new Promise((r) => setTimeout(r, Math.max(0, 420 - (Date.now() - started))))
    if (g !== gen.current) return // 그 사이 "처음부터 다시"를 눌렀으면 이 답은 버린다
    setEntries((prev) => prev.filter((e) => e.k !== 'typing'))
    setBusy(false)
    if (!data) return push(E('bot', { text: SAY.error }))
    setState(data.state)
    if (data.type === 'start') return restartCourse(LMK[data.start.key] || data.start, start.nopo)
    if (data.state?.from?.name !== state?.from?.name) setCourseFrom(null) // 새 출발지로 다시 추천받으면 그쪽을 따른다
    setWhenPick(null) // 서버 state 에 들어갔으니 이제 state.when 을 따른다
    showResponse(data, curMode)
    // 로그인했으면 마이페이지 '추천받은 기록'에 남긴다. 실패해도 대화는 계속한다
    if (me && data.type === 'result' && data.items.length)
      api('/me/history', { method: 'POST', body: { asked: conditionLine(data.state), nopo_ids: data.items.map((it) => it.nopo.id) } }).catch(() => {})
  }

  // 코스: 추천받은 집 중 하나를 고르면 근처 카페·놀거리를 걸어서 도는 코스 (코스 AI 자리)
  function askCourse(items = lastItems) {
    if (!items.length) return push(E('bot', { text: '먼저 노포를 추천받아 봐유.' }))
    push(E('bot', { text: '', q: '어느 집으로 짤까유?' }))
    push(E('chips', { list: items.map((it) => ({ label: it.nopo.name, course: it.nopo })) }))
  }

  // "두 번째 집으로 코스", "거기서 코스도": 말한 집. "거기"면 앞에서 마지막으로 짚은 집이다. 모르면 null
  function saidItem(t) {
    const pick = (s) => {
      const flat = s.replace(/\s/g, '')
      const n = [/첫번?째|1번/, /두번?째|2번/, /세번?째|3번/].findIndex((re) => re.test(flat))
      return lastItems.find((it) => flat.includes(it.nopo.name.replace(/\s/g, ''))) || lastItems[n]
    }
    if (lastItems.length === 1) return lastItems[0]
    const found = pick(t)
    if (found || !/거기|그\s*(집|가게|데)/.test(t)) return found
    const since = entries.slice(entries.findLastIndex((e) => e.k === 'cards') + 1)
    return since.filter((e) => e.k === 'me').reverse().map((e) => pick(e.text)).find(Boolean)
  }

  function restartCourse(from, nopo) {
    setCourseFrom(from)
    if (!nopo) return askCourse()
    const d = distFrom(nopo, from)
    if (nopo.name.includes(from.name)) return push(E('bot', { text: `지금 코스가 ${nopo.name}에서 출발하는 코스여유.` }))
    const name = `${from.name}에서 ${nopo.name}까지`
    if (d.min > 30) return push(E('bot', { text: `${name} 걸어서 ${d.min}분쯤이라 걷는 코스에는 못 넣었어유. 버스나 지하철로 오셔서 코스를 시작하면 좋아유.` }))
    push(E('bot', { text: `${from.name}에서 출발하는 코스로 다시 짰어유. ${name} 걸어서 ${d.min}분쯤이에유.` }))
    showCourse(nopo, from)
  }

  function startOf() {
    if (courseFrom) return courseFrom
    const f = state?.from
    if (!f?.said) return null
    return LMK[f.key] || (f.lat ? f : null) // 대전역·성심당·볼파크가 아니면 서버가 준 좌표를 쓴다
  }

  function showCourse(nopo, from = startOf()) {
    const courses = buildCourses(nopo, from)
    if (!courses[0].spots) return push(E('bot', { text: '이 근처엔 걸어서 갈 카페·놀거리가 없네유.' }))
    const card = E('course', { courses })
    scrollTo.current = card.id
    push(card)
  }

  function startCourse(nopo) {
    push(E('bot', { text: `${nopo.name} 근처 카페랑 놀거리를 걸어서 도는 코스여유.` }))
    showCourse(nopo)
  }

  function pickChip(entry, i, c) {
    if (busy) return
    if (entry.used) return rewind(entry, i)
    if (c.id === 'other') {
      // "그 외 (직접 입력)": 입력창으로
      setPhase(state?.pending || 'first')
      inputRef.current?.focus()
      return
    }
    lockChips({ entry: entry.id, i })
    if (c.course) {
      push(E('me', { text: c.label }))
      return think(() => startCourse(c.course))
    }
    if (c.id) return ask(c.label, c.id)
    return ask(c.send)
  }

  function pickWhen(w) {
    setWhenOpen(false)
    setWhenPick(w)
    // 이미 추천을 받았으면 그 날짜로 바로 다시 고른다. 아직이면 다음 질문·추천부터 반영된다
    if (lastItems.length && mode && !busy) {
      lockChips(null)
      ask(whenSentence(w))
    } else toast?.(`${w.label} 기준으로 골라 드릴게유`)
  }
  const whenNow = whenPick || state?.when

  function sendText() {
    const t = input.trim()
    if (!t || busy || !mode) return
    setInput('')
    lockChips(null)
    if (DEPARTS.test(t) && !WANTS_NOPO.test(t) && lastItems.length) {
      const shown = entries.findLast((e) => e.k === 'course' || e.k === 'cards' || (e.k === 'chips' && e.list[0]?.course))
      if (shown?.k !== 'cards' || /코스/.test(t)) return ask(t, null, { nopo: shown?.courses?.[0].nopo })
    }
    if (/코스/.test(t) && lastItems.length) {
      push(E('me', { text: t }))
      const it = saidItem(t)
      return think(() => (it ? startCourse(it.nopo) : askCourse()))
    }
    // "처음 가보는데", "새로운 곳"은 다시 시작하라는 말이 아니다
    if (/^(처음부터|새로\s*(추천|시작|골라)|(처음(으로)?|새로)$)/.test(t)) return restart()
    ask(t)
  }

  return (
    <>
      <div className="ctop">
        {onHome && (
          <button type="button" onClick={onHome}>
            <Ico name="back" /> 뒤로
          </button>
        )}
        {/* 방식을 고른 뒤에도 여기서 바꿀 수 있다 */}
        {mode && (
          <div className="msw" role="group" aria-label="대화 방식">
            <button type="button" className={mode === 'choice' ? 'on' : ''} onClick={() => switchMode('choice')}>
              고르기
            </button>
            <button type="button" className={mode === 'chat' ? 'on' : ''} onClick={() => switchMode('chat')}>
              쓰기
            </button>
          </div>
        )}
        <button
          type="button"
          className="re"
          onClick={() => {
            restart()
            toast?.('새 대화를 시작했어유')
          }}
        >
          <Ico name="restart" /> 처음부터 다시
        </button>
      </div>
      <div className="msgs" ref={msgs}>
        {entries.map((e, idx) => {
          const prev = entries[idx - 1]
          switch (e.k) {
            case 'hero':
              return (
                <div key={e.id} className="chat-hero">
                  <img src={avatar(false)} alt="" />
                  <div>
                    <span>대전 노포만 30년 넘게 다닌 수달,<br />달수가 골라 드려유</span>
                    <button type="button" className={`when-btn${whenNow ? ' on' : ''}`} onClick={() => setWhenOpen((o) => !o)} aria-expanded={whenOpen}>
                      <Ico name="calendar" /> {whenNow ? `${whenNow.label}${['오늘', '지금'].includes(whenNow.label) ? '' : '에'} 가유` : '날짜·시간 설정'}
                    </button>
                  </div>
                  {whenOpen && <WhenPicker value={whenNow} onPick={pickWhen} onClose={() => setWhenOpen(false)} />}
                </div>
              )
            case 'bot': {
              const cont = prev?.k === 'bot'
              return (
                <div key={e.id} data-eid={e.id} className={`m bot${cont ? ' cont' : ''}`}>
                  <span className="av">
                    <img src={avatar()} alt="" />
                  </span>
                  <div className="col">
                    <b className="who">달수 <small>AI</small></b>
                    <div className="bb">
                      {e.text}
                      {e.q && <span className="q">{e.q}</span>}
                    </div>
                  </div>
                </div>
              )
            }
            case 'typing':
              return (
                <div key={e.id} className={`m bot${prev?.k === 'bot' ? ' cont' : ''}`}>
                  <span className="av">
                    <img src={avatar()} alt="" />
                  </span>
                  <div className="col">
                    <b className="who">달수 <small>AI</small></b>
                    <div className="bb">
                      <span className="typing">
                        <i />
                        <i />
                        <i />
                      </span>
                    </div>
                  </div>
                </div>
              )
            case 'me':
              return (
                <div key={e.id} className="m me">
                  <div className="bb">{e.text}</div>
                </div>
              )
            case 'mode':
              return (
                <div key={e.id} className={`mode${e.used ? ' used' : ''}`}>
                  <button type="button" className={e.pick === 'choice' ? 'pick' : ''} onClick={() => !mode && chooseMode('choice')}>
                    <Ico name="choice" /> {MODE.choice}
                  </button>
                  <button type="button" className={e.pick === 'chat' ? 'pick' : ''} onClick={() => !mode && chooseMode('chat')}>
                    <Ico name="pencil" /> {MODE.chat}
                  </button>
                </div>
              )
            case 'login':
              return me ? null : (
                <button key={e.id} type="button" className="lg-tip" onClick={needLogin}>
                  <span>로그인하고 취향을 골라 두면 거기 맞는 집을 먼저 골라 드려유</span>
                  <b>로그인</b>
                </button>
              )
            case 'cnt':
              return (
                <div key={e.id} className="cnt">
                  {e.text}
                </div>
              )
            case 'chips':
              return (
                <div key={e.id} className={`opts${e.ex ? ' ex' : ''}${e.used ? ' used' : ''}`}>
                  {e.list.map((c, i) => (
                    <button key={c.label + i} type="button" className={e.pick === i ? 'pick' : ''} onClick={() => pickChip(e, i, c)}>
                      {c.label}
                      {c.count != null && <i>{c.count}</i>}
                    </button>
                  ))}
                </div>
              )
            case 'cards':
              return (
                <CardRow key={e.id}>
                  {e.items.map((it) => (
                    <NopoCard
                      key={it.nopo.id}
                      nopo={it.nopo}
                      dish={it.dish}
                      heart
                      criterion={it.criterion?.key}
                      label={it.criterion?.label || (e.prio ? `${prioLabel(e.prio)} 제일 중요하면` : '이 집도 괜찮아유')}
                      why={it.reason + (it.widened ? ` (${it.widened} 조건을 넓혀 찾음)` : '')}
                      distance={itemDistance(it)}
                      onSave={needLogin}
                      onDetail={(n) => openDetail?.(n, e.game)}
                      game={e.game}
                    />
                  ))}
                </CardRow>
              )
            case 'cta':
              return (
                <button
                  key={e.id}
                  type="button"
                  className="cta"
                  disabled={e.used || busy}
                  onClick={() => {
                    setEntries((prev) => prev.map((x) => (x.id === e.id ? { ...x, used: true } : x)))
                    push(E('me', { text: '코스도 추천해 줘' }))
                    think(() => askCourse(e.items)) // 버튼 바로 위에 나온 집들로 짠다
                  }}
                >
                  코스도 추천해 드릴까요?
                </button>
              )
            case 'course':
              return (
                <div key={e.id} data-eid={e.id}>
                  <CourseSwipe courses={e.courses} />
                </div>
              )
            default:
              return null
          }
        })}
      </div>
      <form
        className={`inp${mode ? '' : ' off'}`}
        onSubmit={(ev) => {
          ev.preventDefault()
          sendText()
        }}
      >
        <input
          ref={inputRef}
          value={input}
          onChange={(ev) => setInput(ev.target.value)}
          placeholder={ph}
          autoComplete="off"
          maxLength={200}
          disabled={!mode}
        />
        <button type="submit">보내기</button>
      </form>
    </>
  )
}
