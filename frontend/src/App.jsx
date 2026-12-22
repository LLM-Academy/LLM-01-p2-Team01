// 앱 틀: 1차 시연 프로토타입과 같은 폰 화면 · 상단 로고 · 하단 메뉴 · 로그인 안내 · 알림.
// 하단 메뉴: 노포지도(지도) · 코스 · 홈(가운데, 날씨 수달 + 챗봇) · 도감 · 마이페이지. 챗봇은 홈 안에 합쳐져 있다
import { useCallback, useEffect, useRef, useState } from 'react'
import ChatPage from './pages/ChatPage.jsx'
import HomePage from './pages/HomePage.jsx'
import MapPage from './pages/MapPage.jsx'
import NopoDetail from './components/NopoDetail.jsx'
import CoursePage from './pages/CoursePage.jsx'
import BookPage from './pages/BookPage.jsx'
import MyPage from './pages/MyPage.jsx'
import MyGuest from './pages/MyGuest.jsx'
import { MeContext, api, setLike } from './lib/me.js'
import { forget, useKept } from './lib/shared.js'

const TABS = [
  {
    key: 'map',
    label: '노포지도',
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
  // 홈은 가운데에 두고 둥근 버튼으로 그린다. 그림은 채팅 말풍선 (index.css 의 .t-home)
  { key: 'home', label: '홈', icon: <path d="M12 4c-5 0-8.8 3.1-8.8 7.1 0 2.3 1.2 4.2 3.1 5.5L5.6 20.4l4.3-2.4c.7.1 1.4.2 2.1.2 5 0 8.8-3.1 8.8-7.1S17 4 12 4zM8.2 11.1h.01M12 11.1h.01M15.8 11.1h.01" /> },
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
  {
    key: 'me',
    label: '마이페이지',
    icon: (
      <>
        <circle cx="12" cy="12" r="8.6" />
        <path d="M9 10v.6M15 10v.6M8.6 14.2c1.8 2 5 2 6.800 0" />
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
  const [tab, setTab] = useKept('tab', 'home')
  const [homeChat, setHomeChat] = useState(false) // 홈에서 "채팅하기"를 눌러 대화 중인지
  const [sheet, setSheet] = useState(false)
  const [detail, setDetail] = useState(null) // 상세 카드에 띄운 노포: { nopo, game }
  const [reviewId, setReviewId] = useState(null) // 도감에서 "그래유"를 눌러 리뷰를 쓰러 온 노포 id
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

  // 노포 카드의 이름·"자세히"를 누르면 상세 카드를 연다. game 은 챗봇에서 말한 경기 시각(분)
  const openDetail = useCallback((nopo, game = null) => {
    setDetail({ nopo, game })
    if (!window.history.state?.detail) window.history.pushState({ ...window.history.state, detail: true }, '')
  }, [])
  // 닫기 버튼으로 닫아도 방문 기록에 빈 칸이 남지 않게 한 칸 뒤로 간다
  const closeDetail = () => {
    setDetail(null)
    if (window.history.state?.detail) window.history.back()
  }

  // 휴대폰 뒤로 가기: 탭·대화·상세 창을 하나씩 되돌린다. 주소는 그대로 두고 방문 기록에만 남긴다
  const firstPlace = useRef(true)
  useEffect(() => {
    const now = window.history.state
    if (firstPlace.current) window.history.replaceState({ tab, homeChat }, '')
    else if (now?.tab !== tab || now?.homeChat !== homeChat) window.history.pushState({ tab, homeChat }, '')
    firstPlace.current = false
  }, [tab, homeChat])
  useEffect(() => {
    const onPop = (e) => {
      setDetail(null)
      if (!e.state?.tab) return
      setHomeChat(e.state.homeChat)
      if (e.state.tab === tab) return
      setReviewId(null)
      setTab(e.state.tab)
    }
    addEventListener('popstate', onPop)
    return () => removeEventListener('popstate', onPop)
  }, [tab, setTab])

  // 마이페이지: 로그인한 사용자 (쿠키). 소셜 로그인 전에는 로컬 테스트 로그인(DEV_LOGIN=1)만 있다
  const [me, setMe] = useState(null)
  const [meReady, setMeReady] = useState(false) // 로그인했는지 알기 전에는 도감·마이페이지를 그리지 않는다 (로그인 안내가 깜빡인다)
  const [devLogin, setDevLogin] = useState(false)
  const [devNick, setDevNick] = useState('')
  // 찜·코스 저장·단골은 로그인한 사용자만 (CLAUDE.md)
  const needLogin = useCallback(() => setSheet(true), [])
  const refreshMe = useCallback(
    () =>
      api('/me')
        .then(setMe)
        .catch(() => setMe(null))
        .finally(() => setMeReady(true)),
    [],
  )
  useEffect(() => {
    refreshMe()
    // 카카오 로그인에서 돌아오면 주소 끝의 ?login=ok|fail 을 보고 알려 준 뒤 지운다
    const login = new URLSearchParams(window.location.search).get('login')
    if (login) {
      toast(login === 'ok' ? '로그인했어유' : '로그인을 못 했어유. 다시 해 봐유')
      window.history.replaceState(window.history.state, '', window.location.pathname)
    }
    api('/auth/config')
      .then((c) => setDevLogin(c.dev_login))
      .catch(() => {})
  }, [refreshMe])

  const meCtx = { me, setMe, refreshMe, needLogin, toast }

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

  // 다른 탭에서 가운데 말풍선을 누르면 보던 화면(대화 중이었으면 그 대화)으로 돌아오고, 홈에서 누르면 대화를 연다.
  // 간판(toFirst)은 언제나 날씨 수달 화면으로
  function goTab(key, toFirst) {
    if (toFirst) setHomeChat(false)
    else if (key === 'home' && tab === 'home') setHomeChat(true)
    setReviewId(null)
    if (key !== tab) forget('book_preview', 'book_story') // 다른 탭에 다녀오면 첫 화면부터
    setTab(key)
  }

  return (
    <MeContext.Provider value={meCtx}>
    <div className="phone">
      {/* 홈에서는 머리줄이 큰 가게 간판이 된다 (index.css 의 .bar.shop). 대화 중과 다른 탭에서는 작은 머리줄 */}
      <header className={`bar${tab === 'home' && !homeChat ? ' shop' : ''}`}>
        {/* 간판을 누르면 홈으로. 홈에서는 간판이 배경 그림이라 누를 것이 없다 */}
        <button type="button" className="logo" aria-label="오늘의 노포, 홈으로" disabled={tab === 'home' && !homeChat} onClick={() => goTab('home', true)}>
          <img src="/img/logo.webp" alt="" />
        </button>
        <span className="sub">
          대전 30년 넘은
          <br />
          노포만 추천
        </span>
        {/* 로그인 전에는 "로그인"(누르면 로그인 창), 로그인한 뒤에는 프로필 사진, 사진이 없으면 닉네임(누르면 마이페이지 탭).
            홈 간판에는 두지 않는다. 로그인은 마이페이지 탭에서 할 수 있다 */}
        {(tab !== 'home' || homeChat) && (
          <button type="button" className={`who${me && tab === 'me' ? ' on' : ''}`} onClick={() => (me ? setTab('me') : needLogin())}>
            {me?.avatar_url ? <img src={me.avatar_url} alt="마이페이지" /> : me ? me.nickname || '마이' : '로그인'}
          </button>
        )}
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
          <CoursePage needLogin={needLogin} openDetail={openDetail} />
        </section>
      )}
      {tab === 'book' && meReady && (
        <section className="view on" id="v-book">
          <BookPage needLogin={needLogin} openDetail={openDetail} toast={toast}
            onReview={(id) => { setReviewId(id); setTab('me') }} />
        </section>
      )}

      {/* 마이페이지 탭: 로그인했으면 내 마이페이지, 아니면 로그인 안내와 미리 보기 */}
      {tab === 'me' && meReady &&
        (me ? (
          <section className="view on" id="v-me">
            <MyPage toast={toast} reviewId={reviewId} openDetail={openDetail} />
          </section>
        ) : (
          <section className="view on" id="v-me">
            <MyGuest needLogin={needLogin} toast={toast} openDetail={openDetail} />
          </section>
        ))}

      <nav className="tabs">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            className={`t-${t.key}${tab === t.key ? ' on' : ''}`}
            onClick={() => goTab(t.key)}
            aria-label={t.label}
          >
            <svg viewBox="0 0 24 24">{t.icon}</svg>
            {/* 가운데 홈 버튼은 그림만 보여 준다 (글씨 없음) */}
            {t.key !== 'home' && t.label}
          </button>
        ))}
      </nav>

      {detail && (
        <NopoDetail
          key={detail.nopo.id}
          nopo={detail.nopo}
          game={detail.game}
          onClose={closeDetail}
          onSave={(n, on) =>
            me
              ? api(`/favorites/${n.id}`, { method: on ? 'POST' : 'DELETE' })
                  .then((r) => (setLike(n.id, { likes: r.likes, saved: r.on }), toast(r.on ? '저장했어유' : '저장을 뺐어유'), refreshMe()))
                  .catch((e) => toast(e.message))
              : needLogin()
          }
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
          <h3>로그인하면 더 맞춤으로 추천받아요</h3>
          <p>마이페이지에서 취향을 골라 두면 달수가 거기 맞는 집을 먼저 추천해요. 찜, 코스, 도감도 계정에 저장돼요. 추천과 지도는 로그인 없이도 쓸 수 있어요.</p>
          <div className="lg">
            <button
              type="button"
              className="l-kakao"
              onClick={() => {
                window.location.href = '/api/auth/kakao'
              }}
            >
              카카오로 시작하기
            </button>
          </div>
          <dl className="lg-info">
            <dt>저장</dt>
            <dd>카카오 회원번호, 닉네임</dd>
            <dt>목적</dt>
            <dd>회원 구분, 로그인 유지</dd>
            <dt>기간</dt>
            <dd>탈퇴할 때까지 (탈퇴하면 바로 삭제)</dd>
          </dl>
          <a className="lg-link" href="/privacy/" target="_blank" rel="noopener">
            개인정보처리방침 보기
          </a>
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
