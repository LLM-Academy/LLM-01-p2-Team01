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
function splitQuestion(text) {
  const i = text.lastIndexOf('. ')
  return i < 0 ? ['', text] : [text.slice(0, i + 1), text.slice(i + 2)]
}

function itemDistance(item) {
  if (item.walk_min == null || !item.distance_from) return null
  return fmtDist({ from: item.distance_from.name, m: item.distance_m, min: item.walk_min })
}

// 홈 화면 배경 위에 겹쳐서 그려진다 (HomePage). onHome: 대화를 접고 날씨 수달 화면으로 돌아가기
export default function ChatPage({ needLogin, openDetail, toast, onHome }) {
  const [entries, setEntries] = useState(() => [E('hero'), E('bot', { text: SAY.hello }), E('mode')])
  const [mode, setMode] = useState(null) // 'choice' 골라서 | 'chat' 말로
  const [state, setState] = useState(null)
  const [phase, setPhase] = useState('mode') // 입력창 예시 문장 고르기용
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [lastItems, setLastItems] = useState([])
  const [tick, setTick] = useState(0)
  const sessionId = useRef(newSessionId())
  const gen = useRef(0) // "처음부터 다시"를 누르면 올라간다. 그 전에 기다리던 답은 버린다
  const game = useRef(null) // 손님이 말한 경기 시각(분). 있으면 카드에 "시간 계산" 줄을 더한다
  const msgs = useRef(null)
  const inputRef = useRef(null)

  const scrollTo = useRef(null) // 추천이 나오면 맨 아래가 아니라 이 줄(추천 첫머리)이 위에 오게 한다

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
    setEntries((prev) => prev.map((e) => (e.k === 'mode' ? { ...e, used: true, pick: m } : e)))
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
        const ex = (data.examples || []).map((l) => ({ label: l, send: l }))
        out.push(E('chips', { ex: true, list: [...ex, { label: '처음부터', reset: true }] }))
        out.push(E('cta'))
      } else {
        out.push(E('bot', { text: SAY.afterChat }))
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
      setEntries((prev) => prev.map((e) => (e.k === 'mode' ? { ...e, used: true, pick: 'choice' } : e)))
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
        body: JSON.stringify({ session_id: sessionId.current, mode: curMode, message: text, option_id: optionId, state }),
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
    push(E('course', { co, nopo, off }))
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

  function sendText() {
    const t = input.trim()
    if (!t || busy || !mode) return
    setInput('')
    lockChips(null)
    if (/코스/.test(t) && lastItems.length) {
      push(E('me', { text: t }))
      return think(askCourse)
    }
    if (/^(처음|처음부터|새로)/.test(t)) return restart()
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
                  </div>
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
                  {e.items.map((it, i) => (
                    <NopoCard
                      key={it.nopo.id}
                      nopo={it.nopo}
                      no={i + 1}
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
                <div key={e.id} className="cards">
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
