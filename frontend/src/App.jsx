// 앱 틀: 1차 시연 프로토타입과 같은 폰 화면 · 상단 로고 · 하단 메뉴 · 로그인 안내 · 알림.
// 하단 메뉴: 오늘(홈) · 물어봐유(챗봇) · 골목지도(지도) · 마실(코스) · 단골(찜·도감) (기획서 5장 화면 구성)
import { useCallback, useEffect, useRef, useState } from 'react'
import ChatPage from './pages/ChatPage.jsx'
import HomePage from './pages/HomePage.jsx'
import MapPage from './pages/MapPage.jsx'
import NopoDetail from './components/NopoDetail.jsx'
import CoursePage from './pages/CoursePage.jsx'
import BookPage from './pages/BookPage.jsx'

const TABS = [
  { key: 'home', label: '오늘', icon: <path d="M3.5 10.5 12 3.5l8.5 7V20H14.5v-5.5h-5V20H3.5z" /> },
  {
    key: 'chat',
    label: '물어봐유',
    icon: (
      <>
        <path d="M4 5.5h16v10.5H9.5L5 20v-4H4z" />
        <path d="M8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01" />
      </>
    ),
  },
  {
    key: 'map',
    label: '골목지도',
    icon: (
      <>
        <path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11z" />
        <circle cx="12" cy="10" r="2.3" />
      </>
    ),
  },
  {
    key: 'course',
    label: '마실',
    icon: (
      <>
        <circle cx="6" cy="18" r="2.2" />
        <circle cx="18" cy="6" r="2.2" />
        <path d="M8.2 18H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-7h6.8" />
      </>
    ),
  },
  {
    key: 'book',
    label: '단골',
    icon: (
      <>
        <path d="M5 4h11.5A2.5 2.5 0 0 1 19 6.5V20H7.5A2.5 2.5 0 0 1 5 17.5z" />
        <path d="M5 17.5A2.5 2.5 0 0 1 7.5 15H19" />
      </>
    ),
  },
]

// PC에서는 폰을 400x860 기준으로 그리고 화면 높이에 맞춰 확대·축소 (프로토타입과 같음)
function useFitStage() {
  useEffect(() => {
    const fit = () => {
      const f = Math.min(1.5, (innerHeight - 32) / 860, (innerWidth - 40) / 400)
      document.documentElement.style.setProperty('--fit', Math.max(0.6, f).toFixed(3))
    }
    fit()
    addEventListener('resize', fit)
    return () => removeEventListener('resize', fit)
  }, [])
}

export default function App() {
  const [tab, setTab] = useState('home')
  const [chatKey, setChatKey] = useState(0) // 홈에서 "채팅으로 이동하기"를 누르면 새 대화
  const [sheet, setSheet] = useState(false)
  const [detail, setDetail] = useState(null) // 상세 카드에 띄운 노포: { nopo, game }
  const [toastText, setToastText] = useState('')
  const [toastOn, setToastOn] = useState(false)
  const toastTimer = useRef(null)
  useFitStage()

  const toast = useCallback((text) => {
    setToastText(text)
    setToastOn(true)
    clearTimeout(toastTimer.current)
    toastTimer.current = setTimeout(() => setToastOn(false), 2300)
  }, [])

  // 찜·코스 저장·단골은 로그인한 사용자만 (CLAUDE.md). 소셜 로그인(김지호)이 붙기 전까지는 안내만 한다
  const needLogin = useCallback(() => setSheet(true), [])
  // 노포 카드의 이름·"자세히"를 누르면 상세 카드를 연다. game 은 챗봇에서 말한 경기 시각(분)
  const openDetail = useCallback((nopo, game = null) => setDetail({ nopo, game }), [])

  return (
    <div className="phone">
      <header className="bar">
        <span className="logo">오늘의 노포</span>
        <span className="sub">
          대전 30년 넘은
          <br />
          노포만 추천
        </span>
        <span className="who">로그인 전</span>
      </header>

      {/* 홈은 날씨에 따라 바탕색이 바뀌어서 HomePage가 section을 직접 그린다 */}
      {tab === 'home' && (
        <HomePage
          onGoChat={() => {
            setChatKey((k) => k + 1)
            setTab('chat')
          }}
        />
      )}
      {/* 챗봇은 다른 탭에 다녀와도 대화가 남도록 숨기기만 한다 */}
      <section className={`view${tab === 'chat' ? ' on' : ''}`} id="v-chat">
        <ChatPage key={chatKey} needLogin={needLogin} openDetail={openDetail} toast={toast} />
      </section>
      {tab === 'map' && (
        <section className="view on" id="v-map">
          <MapPage toast={toast} needLogin={needLogin} openDetail={openDetail} />
        </section>
      )}
      {tab === 'course' && (
        <section className="view on" id="v-course">
          <CoursePage needLogin={needLogin} />
        </section>
      )}
      {tab === 'book' && (
        <section className="view on" id="v-book">
          <BookPage needLogin={needLogin} />
        </section>
      )}

      <nav className="tabs">
        {TABS.map((t) => (
          <button key={t.key} type="button" className={tab === t.key ? 'on' : ''} onClick={() => setTab(t.key)}>
            <svg viewBox="0 0 24 24">{t.icon}</svg>
            {t.label}
          </button>
        ))}
      </nav>

      {detail && (
        <NopoDetail
          key={detail.nopo.id}
          nopo={detail.nopo}
          game={detail.game}
          onClose={() => setDetail(null)}
          onSave={needLogin}
          toast={toast}
        />
      )}
      <div
        className={`sheet${sheet ? ' on' : ''}`}
        onClick={(e) => {
          if (e.target === e.currentTarget) setSheet(false)
        }}
      >
        <div className="box">
          <h3>로그인하면 저장할 수 있어요</h3>
          <p>찜, 코스 저장, 도감은 계정에 저장돼요. 추천과 지도는 로그인 없이 쓸 수 있어요.</p>
          <div className="lg">
            {[
              ['l-naver', '네이버'],
              ['l-kakao', '카카오'],
              ['l-google', '구글'],
            ].map(([cls, name]) => (
              <button
                key={name}
                type="button"
                className={cls}
                onClick={() => {
                  setSheet(false)
                  toast(`${name} 로그인은 준비 중이에유`)
                }}
              >
                {name}로 시작하기
              </button>
            ))}
          </div>
          <button type="button" className="x" onClick={() => setSheet(false)}>
            나중에 할게요
          </button>
        </div>
      </div>
      <div className={`toast${toastOn ? ' on' : ''}`}>{toastText}</div>
    </div>
  )
}
