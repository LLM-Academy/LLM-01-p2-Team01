// 앱 틀: 1차 시연 프로토타입과 같은 폰 화면 · 상단 로고 · 하단 메뉴 · 로그인 안내 · 알림.
// 하단 메뉴: 홈(날씨 수달 + 챗봇) · 골목지도(지도) · 코스 · 도감(찜·도감). 챗봇은 홈 안에 합쳐져 있다
import { useCallback, useEffect, useRef, useState } from 'react'
import ChatPage from './pages/ChatPage.jsx'
import HomePage from './pages/HomePage.jsx'
import MapPage from './pages/MapPage.jsx'
import NopoDetail from './components/NopoDetail.jsx'
import CoursePage from './pages/CoursePage.jsx'
import BookPage from './pages/BookPage.jsx'
import MyPage from './pages/MyPage.jsx'
import { MeContext, api } from './lib/me.js'

const TABS = [
  { key: 'home', label: '홈', icon: <path d="M3.5 10.5 12 3.5l8.5 7V20H14.5v-5.5h-5V20H3.5z" /> },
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
    label: '코스',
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
    label: '도감',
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
  const [homeChat, setHomeChat] = useState(false) // 홈에서 "채팅하기"를 눌러 대화 중인지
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

  // 마이페이지: 로그인한 사용자 (쿠키). 소셜 로그인 전에는 로컬 테스트 로그인(DEV_LOGIN=1)만 있다
  const [me, setMe] = useState(null)
  const [devLogin, setDevLogin] = useState(false)
  const [devNick, setDevNick] = useState('')
  const refreshMe = useCallback(
    () =>
      api('/me')
        .then(setMe)
        .catch(() => setMe(null)),
    [],
  )
  useEffect(() => {
    refreshMe()
    api('/auth/config')
      .then((c) => setDevLogin(c.dev_login))
      .catch(() => {})
  }, [refreshMe])

  const meCtx = { me, setMe, refreshMe, needLogin }

  async function doDevLogin() {
    try {
      setMe(await api('/me/dev-login', { method: 'POST', body: { nickname: devNick.trim() } }))
      setSheet(false)
      setTab('me')
      toast('로컬 테스트 계정으로 로그인했어유')
    } catch (e) {
      toast(e.message)
    }
  }

  return (
    <MeContext.Provider value={meCtx}>
    <div className="phone">
      <header className="bar">
        <span className="logo">오늘의 노포</span>
        <span className="sub">
          대전 30년 넘은
          <br />
          노포만 추천
        </span>
        {/* 시연용: 로그인 없이 마이페이지 목업(public/demo/mypage.html)을 앱 안에서 보여 준다 */}
        <button type="button" className={`demo${tab === 'demo' ? ' on' : ''}`} onClick={() => setTab(tab === 'demo' ? 'home' : 'demo')}>
          미리보기
        </button>
        <button type="button" className={`who${tab === 'me' ? ' on' : ''}`} onClick={() => setTab('me')}>
          {me?.avatar_url ? <img src={me.avatar_url} alt="" /> : null}
          {me ? me.nickname || '마이' : '로그인 전'}
        </button>
      </header>

      {/* 홈은 날씨에 따라 바탕색이 바뀌어서 HomePage가 section을 직접 그린다.
          "채팅하기"를 누르면 홈 배경은 그대로 두고 그 위에서 대화한다.
          다른 탭에 다녀와도 대화가 남도록 홈은 지우지 않고 숨기기만 한다 */}
      <HomePage active={tab === 'home'} chatting={homeChat} onChat={() => setHomeChat(true)}>
        <ChatPage needLogin={needLogin} openDetail={openDetail} toast={toast} onHome={() => setHomeChat(false)} />
      </HomePage>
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
          <BookPage needLogin={needLogin} openDetail={openDetail} toast={toast} />
        </section>
      )}

      {tab === 'demo' && (
        <section className="view on" id="v-demo">
          <iframe className="demo-frame" src="/demo/mypage.html?embed=1" title="마이페이지 미리보기" />
        </section>
      )}
      {tab === 'me' && (
        <section className="view on" id="v-me">
          <MyPage toast={toast} />
        </section>
      )}

      <nav className="tabs">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            className={tab === t.key ? 'on' : ''}
            onClick={() => {
              if (t.key === 'home') setHomeChat(false) // 홈을 누르면 언제나 날씨 수달 화면으로
              setTab(t.key)
            }}
          >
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
          {devLogin && (
            <div className="devlogin">
              <p>로컬 테스트 로그인 (배포에는 안 보여유)</p>
              <input value={devNick} maxLength={20} placeholder="테스트 닉네임" onChange={(e) => setDevNick(e.target.value)} />
              <button type="button" disabled={!devNick.trim()} onClick={doDevLogin}>
                테스트 계정으로 시작
              </button>
            </div>
          )}
          <button type="button" className="x" onClick={() => setSheet(false)}>
            나중에 할게요
          </button>
        </div>
      </div>
      <div className={`toast${toastOn ? ' on' : ''}`}>{toastText}</div>
    </div>
    </MeContext.Provider>
  )
}
