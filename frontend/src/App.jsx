import { useEffect, useState } from 'react'
import ChatPage from './pages/ChatPage.jsx'

// 하단 메뉴: 홈 · 챗봇 · 지도 · 코스 · 도감 (기획서 5장 화면 구성)
const TABS = [
  { key: 'home', label: '홈' },
  { key: 'chat', label: '챗봇' },
  { key: 'map', label: '지도' },
  { key: 'course', label: '코스' },
  { key: 'dex', label: '도감' },
]

function HomePage({ onGoChat }) {
  const [health, setHealth] = useState('확인 중...')

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data) => setHealth(`API ${data.status} / DB ${data.db}`))
      .catch(() => setHealth('API 연결 실패'))
  }, [])

  return (
    <section className="page home">
      <h1>오늘의 노포</h1>
      {/* 날씨 마스코트 문구는 날씨 AI가 정해지면 바꾼다. 지금은 날씨를 못 불러왔을 때의 기본 문구 */}
      <div className="bubble bot">어서 와유. 오늘은 어떤 노포가 땡기는지 말해 봐유.</div>
      <div className="chat-row user">
        <button type="button" className="bubble user as-button" onClick={onGoChat}>
          채팅으로 이동하기
        </button>
      </div>
      <p className="health">{health}</p>
    </section>
  )
}

function ComingSoon({ title }) {
  return (
    <section className="page coming-soon">
      <h2>{title}</h2>
      <p>준비 중이에유.</p>
    </section>
  )
}

export default function App() {
  const [tab, setTab] = useState('home')

  return (
    <div className="app">
      <main className="app-main">
        {tab === 'home' && <HomePage onGoChat={() => setTab('chat')} />}
        {/* 챗봇은 다른 탭에 다녀와도 대화가 남도록 숨기기만 한다 */}
        <div hidden={tab !== 'chat'}>
          <ChatPage />
        </div>
        {tab === 'map' && <ComingSoon title="지도" />}
        {tab === 'course' && <ComingSoon title="코스" />}
        {tab === 'dex' && <ComingSoon title="도감" />}
      </main>

      <nav className="bottom-nav">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            className={tab === t.key ? 'active' : ''}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </nav>
    </div>
  )
}
