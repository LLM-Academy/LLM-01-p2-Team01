// 챗봇 화면 (기획서 5-1, 5-2). 대화 상태(state)는 서버가 주는 그대로 다음 요청에 돌려준다.
import { useEffect, useRef, useState } from 'react'
import NopoCard from '../components/NopoCard.jsx'

const FIRST_QUESTION = '오늘 어떤 상황이셔유? 어디서 출발하는지도 말해 주면 좋아유.'
const FIRST_EXAMPLES = [
  '대전역에서 출발, 해장할 국밥',
  '성심당 들렀다가 걸어갈 수 있는 국숫집',
  '6시 반 경기 전에 볼파크 근처 노포',
  '엄마랑 조용한 데서 저녁',
]

function newSessionId() {
  return crypto.randomUUID ? crypto.randomUUID() : String(Date.now())
}

export default function ChatPage() {
  const [mode, setMode] = useState(null) // 'choice' 객관식 | 'chat' 서술형
  const [messages, setMessages] = useState([])
  const [state, setState] = useState(null)
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [sessionId, setSessionId] = useState(newSessionId)
  const inputRef = useRef(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  function start(selected) {
    setMode(selected)
    setState(null)
    setSessionId(newSessionId())
    setMessages([{ role: 'bot', type: 'question', message: FIRST_QUESTION, examples: FIRST_EXAMPLES }])
  }

  function restart() {
    setMode(null)
    setMessages([])
    setState(null)
    setInput('')
  }

  async function send(text, optionId = null) {
    if (!text.trim() || loading) return
    if (optionId === 'other') {
      // "그 외 (직접 입력)": 입력 칸으로 보낸다
      inputRef.current?.focus()
      return
    }
    setMessages((prev) => [...prev, { role: 'user', message: text }])
    setInput('')
    setLoading(true)
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: sessionId, mode, message: text, option_id: optionId, state }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setState(data.state)
      setMessages((prev) => [...prev, { role: 'bot', ...data }])
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: 'bot', type: 'reply', message: '잠깐 문제가 생겼어유. 조금 있다 다시 해 봐유.' },
      ])
    } finally {
      setLoading(false)
    }
  }

  if (!mode) {
    return (
      <section className="page chat-start">
        <div className="bubble bot">어떻게 얘기할까유? 편한 쪽으로 골라 봐유.</div>
        <div className="mode-buttons">
          <button type="button" onClick={() => start('choice')}>
            <strong>골라서 답할래유</strong>
            <span>보기를 눌러서 답해요</span>
          </button>
          <button type="button" onClick={() => start('chat')}>
            <strong>말로 할래유</strong>
            <span>직접 써서 답해요</span>
          </button>
        </div>
      </section>
    )
  }

  const last = messages.length - 1
  return (
    <section className="page chat">
      <div className="chat-header">
        <span>{mode === 'choice' ? '골라서 답하는' : '말로 하는'} 중</span>
        <button type="button" className="link-button" onClick={restart}>
          처음부터
        </button>
      </div>

      <div className="chat-log">
        {messages.map((m, i) => (
          <div key={i} className={`chat-row ${m.role}`}>
            <div className={`bubble ${m.role}`}>{m.message}</div>

            {m.widened_note && <p className="widened-note">{m.widened_note}</p>}

            {m.items?.length > 0 && (
              <div className="cards">
                {m.items.map((item, k) => (
                  <NopoCard key={item.nopo.id} item={item} rank={k + 1} />
                ))}
              </div>
            )}

            {/* 보기 버튼은 마지막 메시지에서만 누를 수 있다. "말로 할래유"는 보기 없이 글로만 답한다 */}
            {i === last && mode === 'choice' && m.options?.length > 0 && (
              <div className="options">
                {m.options.map((o) => (
                  <button key={o.id} type="button" disabled={loading} onClick={() => send(o.label, o.id)}>
                    {o.label}
                    {o.count != null && <span className="count">{o.count}</span>}
                  </button>
                ))}
              </div>
            )}

            {i === last && m.examples?.length > 0 && (
              <div className="examples">
                {m.examples.map((ex) => (
                  <button key={ex} type="button" disabled={loading} onClick={() => send(ex)}>
                    {ex}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && <div className="bubble bot typing">찾아보는 중이에유…</div>}
        <div ref={bottomRef} />
      </div>

      <form
        className="chat-input"
        onSubmit={(e) => {
          e.preventDefault()
          send(input)
        }}
      >
        <input
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="편하게 말해 봐유"
          maxLength={200}
        />
        <button type="submit" disabled={loading || !input.trim()}>
          보내기
        </button>
      </form>
    </section>
  )
}
