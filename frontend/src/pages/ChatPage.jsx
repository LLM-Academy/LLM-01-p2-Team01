// 챗봇 "물어봐유" (기획서 5-1, 5-2). 화면 모양과 흐름은 1차 시연 프로토타입과 같고,
// 알아듣기·질문·추천은 서버(/api/chat)가 한다. 대화 상태(state)는 서버가 주는 그대로 다음 요청에 돌려준다.
import { useEffect, useRef, useState } from 'react'
import NopoCard from '../components/NopoCard.jsx'
import { CourseReceipt } from '../components/Course.jsx'
import { LMK, avatar, buildCourse, fmtDist } from '../lib/shared.js'
import { parseGame } from '../lib/time.js'

const SAY = {
  hello: '어서 와유. 나는 달수여.\n대전 노포 골라 주는 수달이여.\n어떻게 얘기하는 게 편혀유?',
  first: '오늘 어떤 상황이셔유?\n어디서 출발하는지도 말해 주면 좋아유.',
  afterChat: '멀거나 별로면 편하게 말해 줘유. 코스도 원하면 "코스"라고 해 줘유.',
  error: '잠깐 문제가 생겼어유. 조금 있다 다시 해 봐유.',
}
const FIRST_EXAMPLES = [
  '대전역에서 출발, 해장할 국밥',
  '성심당 들렀다가 걸어갈 수 있는 국숫집',
  '6시 반 경기 전에 볼파크 근처 노포',
  '엄마랑 조용한 데서 저녁',
]
// 입력창 예시 문장: 여러 개를 돌아가며 보여 준다
const PH = {
  first: ['대전역 도착인데 뜨끈한 거', '성심당 빵 사고 걸어갈 만한 데', '야구 보기 전에 배 채울 곳', '엄마랑 조용히 밥 먹을 데', '비 오는데 칼국수 땡겨', '혼자 소주 한잔할 노포'],
  area: ['대전역 근처', '성심당 쪽', '볼파크 근처', '유성온천 쪽', '중앙시장 근처'],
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
  return (
    <div className="when-pick" role="dialog" aria-label="가는 날짜와 시간">
      <div className="when-hd">
        <b>언제 가셔유?</b>
        <p>그날 문 여는 집만, 그날 날씨에 맞춰 골라 드려유.</p>
      </div>
      <div className="wheels">
        <Wheel label="날짜" items={days} value={day} onChange={(d) => { setDay(d); setMin((m) => fit(d, m)) }} />
        <Wheel
          label="시간"
          items={[['', '종일'], ...timesFor(day).map((m) => [String(m), `${m < 720 ? '오전' : '오후'} ${hhmm(m > 779 ? m - 720 : m)}`])]}
          value={min}
          onChange={setMin}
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
const NEXT = [{ label: '더 추천받기', send: MORE }, { label: '새로 추천받기', again: true }]

export default function ChatPage({ needLogin, openDetail, toast, onHome }) {
  const [entries, setEntries] = useState(() => [E('hero'), E('bot', { text: SAY.hello }), E('mode')])
  const [mode, setMode] = useState(null) // 'choice' 골라서 | 'chat' 말로
  const [state, setState] = useState(null)
  const [phase, setPhase] = useState('mode') // 입력창 예시 문장 고르기용
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [lastItems, setLastItems] = useState([])
  const [tick, setTick] = useState(0)
  const [whenPick, setWhenPick] = useState(null) // 머리 카드에서 고른 날짜·시간 (다음 요청에 실어 보냄)
  const [whenOpen, setWhenOpen] = useState(false)
  const sessionId = useRef(newSessionId())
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
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 2600)
    return () => clearInterval(t)
  }, [])
  const phList = PH[phase] || ['편하게 말해 줘유']
  const ph = phList[tick % phList.length]

  const push = (...xs) => setEntries((prev) => [...prev, ...xs])
  // 새로 말하면 앞의 보기는 못 누르게 하고, 누른 보기는 표시한다
  const lockChips = (pickedId) =>
    setEntries((prev) => prev.map((e) => (e.k === 'chips' && !e.used ? { ...e, used: true, pick: e.id === pickedId?.entry ? pickedId.i : e.pick } : e)))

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
    push(E('me', { text: m === 'choice' ? '골라서 답할래유' : '말로 할래유' }))
    think(() => {
      push(E('bot', { text: SAY.first }))
      if (m === 'choice') push(E('chips', { ex: true, list: FIRST_EXAMPLES.map((l) => ({ label: l, send: l })) }))
      setPhase('first')
      inputRef.current?.focus()
    }, 300)
  }

  // 대화 도중에 방식 바꾸기: 하던 대화는 그대로 두고, 다음 질문부터 새 방식으로 묻는다
  function switchMode(m) {
    if (m === mode || busy) return
    setMode(m)
    lockChips(null)
    push(
      E('me', { text: m === 'choice' ? '골라서 답할래유' : '말로 할래유' }),
      E('bot', { text: m === 'choice' ? '알겠어유. 다음 질문부터 보기를 드릴게유.' : '알겠어유. 이제 편하게 말로 해 줘유.' }),
    )
    if (m === 'chat') {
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
    setMode(null)
    setPhase('mode')
    sessionId.current = newSessionId()
    setEntries([E('hero'), E('bot', { text: SAY.hello }), E('mode')])
  }

  // 지난 대화는 화면에 남겨 두고, 추천만 새로 시작한다 (방식도 다시 고름)
  function again() {
    gen.current += 1
    game.current = null
    setBusy(false)
    setInput('')
    setState(null)
    setLastItems([])
    setMode(null)
    setPhase('mode')
    lockChips(null)
    sessionId.current = newSessionId()
    push(E('me', { text: '새로 추천받을래유' }), E('bot', { text: '좋아유, 새로 골라 드릴게유. 이번엔 어떻게 얘기하는 게 편혀유?' }), E('mode'))
  }

  function showResponse(data, curMode) {
    const out = []
    if (data.type === 'question') {
      const [summary, q] = splitQuestion(data.message)
      out.push(E('bot', { text: summary, q }))
      out.push(E('cnt', { text: `질문 ${data.state?.question_count ?? 1} / 최대 5` }))
      if (curMode === 'choice' && data.options?.length) {
        out.push(E('chips', { list: data.options.map((o) => ({ label: o.label, id: o.id, count: o.count })) }))
      }
      setPhase(curMode === 'choice' && data.options?.length ? 'choice' : data.state?.pending || 'first')
    } else if (data.type === 'result') {
      out.push(E('bot', { text: data.message }))
      if (data.when_note) out.push(E('bot', { text: data.when_note }))
      if (data.widened_note) out.push(E('bot', { text: data.widened_note }))
      const prio = data.state?.phase === 'priority' ? data.state.priority : null
      out.push(E('cards', { items: data.items, prio, game: game.current }))
      setLastItems(data.items)
      scrollTo.current = out[0].id
      if (curMode === 'choice') {
        const ex = (data.examples || []).filter((l) => l !== MORE).map((l) => ({ label: l, send: l }))
        out.push(E('chips', { ex: true, list: [...ex, ...NEXT] }))
        out.push(E('cta'))
      } else {
        out.push(E('bot', { text: SAY.afterChat }))
        out.push(E('chips', { ex: true, list: NEXT }))
      }
      setPhase('result')
    } else if (data.type === 'priority') {
      out.push(E('bot', { text: data.message }))
      if (curMode === 'choice' && data.options?.length) {
        out.push(E('chips', { list: data.options.map((o) => ({ label: o.label, id: o.id })) }))
      }
      setPhase('priority')
    } else {
      out.push(E('bot', { text: data.message }))
      if (curMode === 'choice' && data.examples?.length) {
        out.push(E('chips', { ex: true, list: data.examples.map((l) => ({ label: l, send: l })) }))
      }
    }
    push(...out)
  }

  async function ask(text, optionId = null) {
    // 말하기 전에 방식을 안 골랐으면 "골라서 답할래유"로 시작 (프로토타입과 같음)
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
    setBusy(true)
    push(E('typing'))
    const started = Date.now()
    let data = null
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId.current, mode: curMode, message: text, option_id: optionId,
          // 머리 카드에서 고른 날짜는 대화 상태에 넣어 보낸다. 그러면 서버가 "언제 가셔유?"를 다시 묻지 않는다
          state: whenPick ? { ...(state || {}), when: whenPick, when_said: false } : state,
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
    setWhenPick(null) // 서버 state 에 들어갔으니 이제 state.when 을 따른다
    showResponse(data, curMode)
  }

  // 코스: 추천받은 집 중 하나를 고르면 근처 카페·놀거리를 걸어서 도는 코스 (코스 AI 자리)
  function askCourse() {
    if (!lastItems.length) return push(E('bot', { text: '먼저 노포를 추천받아 봐유.' }))
    push(E('bot', { text: '', q: '어느 집으로 짤까유?' }))
    push(E('chips', { list: lastItems.map((it) => ({ label: it.nopo.name, course: it.nopo })) }))
  }

  function startOf() {
    const f = state?.from
    if (!f?.said) return null
    return LMK[f.key] || (f.lat ? f : null) // 대전역·성심당·볼파크가 아니면 서버가 준 좌표를 쓴다
  }

  function showCourse(nopo, off) {
    const co = buildCourse(nopo, off, startOf())
    if (!co.spots) return push(E('bot', { text: '이 근처엔 다른 데가 없네유. 보던 코스를 그대로 봐 주셔유.' }))
    const card = E('course', { co, nopo, off })
    scrollTo.current = card.id
    push(card)
  }

  function pickChip(entry, i, c) {
    if (busy || entry.used) return
    if (c.id === 'other') {
      // "그 외 (직접 입력)": 입력창으로
      setPhase(state?.pending || 'first')
      inputRef.current?.focus()
      return
    }
    lockChips({ entry: entry.id, i })
    if (c.reset) return restart()
    if (c.again) return again()
    if (c.course) {
      push(E('me', { text: c.label }))
      return think(() => {
        push(E('bot', { text: '근처 카페랑 놀거리를 걸어서 도는 코스여유.' }))
        showCourse(c.course, 0)
      })
    }
    if (c.id) return ask(c.label, c.id)
    return ask(c.send)
  }

  function pickWhen(w) {
    setWhenOpen(false)
    setWhenPick(w)
    // 이미 추천을 받았으면 그 날짜로 바로 다시 고른다. 아직이면 다음 질문·추천부터 반영된다
    if (lastItems.length && mode && !busy) ask(whenSentence(w))
    else toast?.(`${w.label} 기준으로 골라 드릴게유`)
  }
  const whenNow = whenPick || state?.when

  function sendText() {
    const t = input.trim()
    if (!t || busy || !mode) return
    setInput('')
    lockChips(null)
    if (/코스/.test(t) && lastItems.length) {
      push(E('me', { text: t }))
      return think(askCourse)
    }
    if (/^(처음|처음부터)/.test(t)) return restart()
    if (/^새로/.test(t)) return again()
    ask(t)
  }

  return (
    <>
      <div className="ctop">
        {onHome && (
          <button type="button" onClick={onHome}>
            ‹ 접기
          </button>
        )}
        {/* 방식을 고른 뒤에도 여기서 바꿀 수 있다 */}
        {mode && (
          <div className="msw" role="group" aria-label="대화 방식">
            <button type="button" className={mode === 'choice' ? 'on' : ''} onClick={() => switchMode('choice')}>
              골라서
            </button>
            <button type="button" className={mode === 'chat' ? 'on' : ''} onClick={() => switchMode('chat')}>
              말로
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
          ↺ 처음부터 다시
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
                    <small>오늘의 노포</small>
                    <b>달수의 추천</b>
                    <span>대전 노포만 30년 넘게 다닌 수달, 달수가 골라 드려유</span>
                    <button type="button" className={`when-btn${whenNow ? ' on' : ''}`} onClick={() => setWhenOpen((o) => !o)} aria-expanded={whenOpen}>
                      🗓 {whenNow ? `${whenNow.label}${['오늘', '지금'].includes(whenNow.label) ? '' : '에'} 가유` : '날짜·시간 설정'}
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
                    <b className="who">달수</b>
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
                    <b className="who">달수</b>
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
                    <b>골라서 답할래유</b>보기를 눌러서 답해요
                  </button>
                  <button type="button" className={e.pick === 'chat' ? 'pick' : ''} onClick={() => !mode && chooseMode('chat')}>
                    <b>말로 할래유</b>직접 써서 답해요
                  </button>
                </div>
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
                <div key={e.id} className="cards">
                  {e.items.map((it) => (
                    <NopoCard
                      key={it.nopo.id}
                      nopo={it.nopo}
                      heart
                      criterion={it.criterion?.key}
                      label={it.criterion?.label || (e.prio ? `${PRIO_LABEL[e.prio]} 제일 중요하면` : '이 집도 괜찮아유')}
                      why={it.reason + (it.widened ? ` (${it.widened} 조건을 넓혀 찾음)` : '')}
                      distance={itemDistance(it)}
                      onSave={needLogin}
                      onDetail={(n) => openDetail?.(n, e.game)}
                      game={e.game}
                    />
                  ))}
                </div>
              )
            case 'cta':
              return (
                <button
                  key={e.id}
                  type="button"
                  className="cta"
                  disabled={e.used}
                  onClick={() => {
                    setEntries((prev) => prev.map((x) => (x.id === e.id ? { ...x, used: true } : x)))
                    push(E('me', { text: '코스도 추천해 줘' }))
                    think(askCourse)
                  }}
                >
                  코스도 추천해 드릴까요?
                </button>
              )
            case 'course':
              return (
                <div key={e.id} data-eid={e.id} className="cards">
                  <CourseReceipt
                    course={e.co}
                    onOther={() => {
                      push(E('me', { text: '다른 코스' }))
                      if (!e.co.more) return think(() => push(E('bot', { text: '이 근처엔 다른 데가 없네유.' })))
                      think(() => showCourse(e.nopo, e.off + 2))
                    }}
                    onSave={needLogin}
                  />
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
