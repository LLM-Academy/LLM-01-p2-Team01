// 홈: 노포 가게 앞에 선 달수가 날씨에 맞는 음식을 권한다 (기획서 MVP 날씨 마스코트).
// 배경(가게)은 /img/home_bg.webp, 메뉴판은 /img/home_board.webp 이고, 날씨·말풍선·메뉴판 글씨는 그 위에 진짜 글씨로 얹는다.
// 대전 날씨는 하루 4번(7·11·17·21시)만 새로 불러와, 같은 시간대엔 누구나 같은 날씨·문구를 본다.
// 문구는 서버의 날씨 AI가 쓴다(/api/weather). 못 받으면 아래 WX 에 날씨별로 정해 둔 음식을 권한다.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { skinImg, useSkin } from '../lib/dex.js'
import { avatar, getJson, store } from '../lib/shared.js'

const WX = {
  freezing: { food: '뜨끈한 국밥', menu: '국밥' },
  cold: { food: '뜨끈한 칼국수', menu: '칼국수' },
  rain: { food: '뜨끈한 칼국수', menu: '칼국수' },
  autumn: { food: '두루치기에 밥 한 공기', menu: '두루치기' },
  spring: { food: '백반 한 상', menu: '백반' },
  hot: { food: '시원한 냉면', menu: '냉면' },
}
const wxKind = (t, rain) =>
  rain && t < 20 ? 'rain' : t <= -3 ? 'freezing' : t <= 7 ? 'cold' : t <= 16 ? 'autumn' : t <= 25 ? 'spring' : 'hot'
function WTXT(c) {
  if (c === 0) return '맑음'
  if (c <= 3) return '구름'
  if (c <= 48) return '안개'
  if (c <= 67 || (c >= 80 && c <= 82)) return '비'
  if (c <= 86) return '눈'
  return '천둥'
}

const WX_SLOTS = [7, 11, 17, 21]
function wxSlot(d = new Date()) {
  const h = d.getHours()
  const k = WX_SLOTS.filter((x) => x <= h).pop()
  const day = new Date(d)
  if (k == null) day.setDate(day.getDate() - 1)
  return `${day.getFullYear()}-${day.getMonth() + 1}-${day.getDate()}-${k ?? 21}`
}

const WX_URL =
  'https://api.open-meteo.com/v1/forecast?latitude=36.35&longitude=127.38&current=temperature_2m,weather_code&hourly=precipitation,snowfall&past_hours=6&forecast_hours=1&timezone=Asia%2FSeoul'

async function loadWx() {
  const cached = store('wx5')
  if (cached && cached.slot === wxSlot()) return cached.data
  const j = await getJson(WX_URL, 4000)
  const t = Math.round(j.current.temperature_2m)
  const c = j.current.weather_code
  // 달수 한마디. AI 가 늦거나 못 쓰면 정해 둔 문구가 나온다
  const { slot, line } = await getJson(`/api/weather?code=${c}&temp=${j.current.temperature_2m}`, 12000).catch(() => ({}))
  const rain = (c >= 51 && c <= 67) || (c >= 80 && c <= 82)
  const sum = (a) => (a || []).reduce((x, y) => x + (y || 0), 0)
  const pr = sum(j.hourly?.precipitation)
  const sn = sum(j.hourly?.snowfall)
  const data = { t, txt: WTXT(c), kind: wxKind(t, rain), wet: pr >= 1 && sn < 0.5, snowy: sn >= 0.5, line }
  if (line) store('wx5', { slot, data }) // AI 문구를 못 받았으면 다음에 열 때 다시 묻는다
  return data
}

// 달수 인사말. 위에 있을수록 먼저: 오랜만에 온 사람 → 식사 시간 → 평소. 날씨는 큰 간판 아래 날씨 포스터에 있어서 여기서는 말하지 않는다
const LONG_DAYS = 7 // 마지막으로 온 지 이만큼 지나면 "오랜만"
const LUNCH = [11, 14] // 11:00 ~ 13:59
const DINNER = [17, 20] // 17:00 ~ 19:59

// 마지막으로 온 때는 이 기기의 브라우저에만 저장한다. 앱을 열 때 한 번만 읽고 새로 적는다
function checkLongTime() {
  const last = store('last_visit')
  try {
    store('last_visit', Date.now())
  } catch {
    /* 저장이 막힌 브라우저면 평소 인사만 한다 */
  }
  return last != null && Date.now() - last >= LONG_DAYS * 24 * 60 * 60 * 1000
}
const longTime = checkLongTime()

function greeting() {
  const h = new Date().getHours()
  const during = ([from, to]) => h >= from && h < to
  if (longTime) return '오랜만에 오셨네요!'
  if (during(LUNCH)) return '함께 점심 메뉴를 골라봐요!'
  if (during(DINNER)) return '함께 저녁 메뉴를 골라봐요!'
  return '오늘 메뉴는 달수와 골라봐요!'
}

const rnd = (a, b) => a + Math.random() * (b - a)

// 날씨 효과: 눈·비·꽃잎·낙엽. 가게 앞이라 하늘이 없어서 구름·해는 날씨 칸의 그림으로만 보여 준다
function makeFx(fx) {
  const n = { snow: 30, rain: 36, petal: 14, leaf: 12 }[fx] || 0
  return Array.from({ length: n }, () => {
    const dur = fx === 'rain' ? rnd(0.6, 0.9) : fx === 'snow' ? rnd(6, 11) : rnd(8, 13)
    const sz = fx === 'snow' ? rnd(0.6, 1.5) : fx === 'rain' ? rnd(0.8, 1.2) : rnd(0.8, 1.3)
    return { left: `${rnd(-5, 100)}%`, animationDuration: `${dur}s`, animationDelay: `-${rnd(0, 12)}s`, scale: String(sz) }
  })
}

// 날씨 포스터 그림. 옛날 인쇄물처럼 남색 선에 색 두세 가지만 쓴다
const INK = '#2E4260'
const PAPER = '#F4E7C6'
const line = { stroke: INK, strokeWidth: 1.7, strokeLinejoin: 'round', strokeLinecap: 'round' }
const CLOUD = 'M9 19h15a5 5 0 0 0 0-10 7 7 0 0 0-13-2 5 5 0 0 0-2 12z'
const ICONS = {
  cloud: <path d="M9 24h15a5 5 0 0 0 0-10 7 7 0 0 0-13-2 5 5 0 0 0-2 12z" fill={PAPER} {...line} />,
  rain: (
    <>
      <path d={CLOUD} fill={PAPER} {...line} />
      <path d="M11 23l-2 4M17 23l-2 4M23 23l-2 4" {...line} strokeWidth="2.4" />
    </>
  ),
  snow: (
    <>
      <path d={CLOUD} fill={PAPER} {...line} />
      <g fill={PAPER} {...line} strokeWidth="1.4">
        <circle cx="10" cy="25" r="1.9" />
        <circle cx="16.5" cy="28" r="1.9" />
        <circle cx="23" cy="25" r="1.9" />
      </g>
    </>
  ),
  fog: <path d="M7 8h18M4 14h20M8 20h20M6 26h15" {...line} strokeWidth="2.8" />,
  bolt: (
    <>
      <path d={CLOUD} fill={PAPER} {...line} />
      <path d="M18.5 14.5l-7 8.5h4.2l-2 7.5 8-10h-4.4l3-6z" fill="#E9A32B" {...line} strokeWidth="1.4" />
    </>
  ),
  sun: (
    <>
      <circle cx="16" cy="16" r="7" fill="#E58A35" {...line} />
      <path d="M16 3v3M16 26v3M3 16h3M26 16h3M7 7l2 2M23 23l2 2M7 25l2-2M23 9l2-2" {...line} strokeWidth="2.2" />
    </>
  ),
  petal: (
    <>
      <g fill="#E7A096" {...line} strokeWidth="1.4">
        <circle cx="16" cy="8" r="4.6" />
        <circle cx="24" cy="16" r="4.6" />
        <circle cx="16" cy="24" r="4.6" />
        <circle cx="8" cy="16" r="4.6" />
      </g>
      <circle cx="16" cy="16" r="4.4" fill="#E9A32B" {...line} strokeWidth="1.4" />
    </>
  ),
  leaf: (
    <>
      <path d="M6 26C6 12 14 6 27 5c0 13-7 21-21 21z" fill="#E58A35" {...line} />
      <path d="M6 26L20 12" {...line} />
    </>
  ),
}

function monthKind() {
  const m = new Date().getMonth() + 1
  return m <= 2 || m === 12 ? 'cold' : m <= 5 ? 'spring' : m <= 8 ? 'hot' : 'autumn'
}

function fxOf(kind, txt) {
  if (txt === '비' || kind === 'rain') return 'rain'
  if (txt === '눈' || kind === 'freezing') return 'snow'
  if (kind === 'spring') return 'petal'
  if (kind === 'autumn') return 'leaf'
  if (kind === 'hot' || txt === '맑음') return 'sun'
  return 'cloud'
}

// 말풍선은 달수 머리 위에 붙어 위로 자란다. 문구가 길거나 화면이 짧아 간판에 닿으면
// 넓고 촘촘하게(tight) → 지난 날씨 말 빼기(short) → 글씨 줄이기(--k) 순서로 들어갈 때까지 맞춘다
const FITS = [['', 1], ['tight', 1], ['tight', 0.93], ['tight short', 1], ['tight short', 0.93], ['tight short', 0.86], ['tight short', 0.8], ['tight short', 0.72], ['tight short', 0.64]]
function fitBubble(el) {
  if (!el.offsetParent) return // 대화 중이거나 다른 탭
  const sign = document.querySelector('.bar.shop')
  if (!sign) return
  const top = sign.getBoundingClientRect().bottom
  for (const [cls, k] of FITS) {
    el.classList.remove('tight', 'short')
    if (cls) el.classList.add(...cls.split(' '))
    el.style.setProperty('--k', k)
    // 떠오르는 움직임(margin) 중에 재도 다 뜬 자리로 계산한다
    if (el.getBoundingClientRect().top + parseFloat(getComputedStyle(el).marginBottom) >= top + 6) return
  }
}

// 날씨 포스터의 그림. 포스터에 "비"·"구름" 글씨가 없으니 그림이 실제 날씨와 꼭 같아야 한다
const WX_ICON = { 맑음: 'sun', 구름: 'cloud', 안개: 'fog', 비: 'rain', 눈: 'snow', 천둥: 'bolt' }

// active: 홈 탭이 보이는 중인지. chatting: "채팅하기"를 눌러 대화 중인지. children: 홈 배경 위에 올릴 챗봇 화면
export default function HomePage({ active, chatting, onChat, children }) {
  const [wx, setWx] = useState(null) // null = 불러오는 중, {fail:true} = 실패
  const [hop, setHop] = useState(false)
  const bub = useRef(null)
  useLayoutEffect(() => fitBubble(bub.current), [wx, active, chatting])
  useEffect(() => {
    const el = bub.current
    const fit = () => fitBubble(el)
    const ro = new ResizeObserver(fit)
    ro.observe(el.closest('#v-home'))
    document.fonts.addEventListener('loadingdone', fit) // 손글씨 글꼴이 늦게 오면 글 크기가 달라진다
    return () => {
      ro.disconnect()
      document.fonts.removeEventListener('loadingdone', fit)
    }
  }, [])
  const skin = useSkin() // 도감에서 해금해 입힌 달수 옷. 없으면 기본 앞치마

  useEffect(() => {
    let alive = true
    let timer
    const run = () => {
      loadWx()
        .then((d) => alive && setWx(d))
        .catch(() => alive && setWx({ fail: true }))
      // 다음 시간대(7·11·17·21시)에 다시 불러온다
      const d = new Date()
      const next = WX_SLOTS.find((x) => x > d.getHours())
      const t = new Date(d)
      if (next == null) {
        t.setDate(t.getDate() + 1)
        t.setHours(WX_SLOTS[0], 0, 5, 0)
      } else t.setHours(next, 0, 5, 0)
      timer = setTimeout(run, t - d)
    }
    run()
    return () => {
      alive = false
      clearTimeout(timer)
    }
  }, [])

  const loading = wx === null
  const ok = wx && !wx.fail
  const kind = ok ? wx.kind : monthKind()
  const t = ok ? wx.t : null
  const txt = ok ? wx.txt : ''
  const line = ok ? wx.line : null
  const w = line || WX[kind]
  const [before, after] = line ? line.text.split(line.menu) : []
  const fx = fxOf(kind, txt)
  const parts = useMemo(() => makeFx(fx), [fx])
  const wet = ok && wx.wet && fx !== 'rain'
  const snowy = ok && wx.snowy
  const tail = /상|공기/.test(WX[kind].food) ? '어떠유?' : '한 그릇 어떠유?'

  return (
    <section className={`view${active ? ' on' : ''}${chatting ? ' chat' : ''}`} id="v-home">
      {/* 가게 그림. 안에 있는 것들의 자리는 그림 크기에 대한 %라서 화면이 커져도 같이 움직인다 */}
      <div className="h-shop">
        <img className="h-bg" src="/img/home_bg.webp" alt="" />
        {wet && (
          <>
            <i className="pd p1" />
            <i className="pd p2" />
          </>
        )}
        {snowy && (
          <>
            <i className="sp s1" />
            <i className="sp s2" />
          </>
        )}
        <img className="h-board" src="/img/home_board.webp" alt="" />
        <div className="h-menu">
          <small>오늘의 메뉴</small>
          <b className={w.menu.length > 3 ? 'long' : ''}>{w.menu}</b>
        </div>
        <div className="h-shadow" />
        <img
          className={`h-otter${hop ? ' hop' : ''}${skin ? ` wear-${skin}` : ''}`}
          src={skin ? skinImg(skin) : avatar(false)}
          alt="노포 앞에서 인사하는 달수"
          onClick={() => {
            setHop(false)
            requestAnimationFrame(() => setHop(true))
          }}
          onAnimationEnd={(e) => {
            if (e.animationName === 'hop') setHop(false)
          }}
        />
        <div className={`fx fx-${fx}`}>
          {parts.map((style, i) => (
            <i key={i} style={style} />
          ))}
        </div>
        <div className="h-bub" ref={bub}>
          {loading ? (
            <span className="dots">
              <i />
              <i />
              <i />
            </span>
          ) : (
            <>
              {wet && <p className="past">아까 비가 많이 와서 길이 젖었슈. 발밑 조심혀유.</p>}
              {snowy && fx !== 'snow' && <p className="past">눈이 쌓여서 길이 미끄러워유. 살살 걸어유.</p>}
              <p>
                {greeting()}
                <br />
                {line ? (
                  <>
                    {before}
                    <b>{line.menu}</b>
                    {after}
                  </>
                ) : (
                  <>
                    {t != null ? '이런 날은' : '오늘 같은 날은'} <b>{w.food}</b>
                    <br />
                    {tail}
                  </>
                )}
              </p>
            </>
          )}
          {/* 채팅하기는 날씨를 불러오는 중에도 누를 수 있다 */}
          <button type="button" onClick={onChat}>
            채팅하기
          </button>
        </div>
      </div>

      <div className="h-top" role="img" aria-label={t != null ? `대전 날씨 ${txt}, ${t}도` : '대전 날씨'}>
        <svg className="wi" viewBox="0 0 32 32">
          {ICONS[WX_ICON[txt] || fx]}
        </svg>
        <b className={t == null ? 'no' : ''}>{t != null ? `${t}°` : loading ? '' : '준비 중'}</b>
        <span>대전날씨</span>
      </div>
      {/* 대화 중에만 보이는 천막 (위 간판이 작은 머리줄로 바뀐다) */}
      <div className="h-awnwrap">
        <div className="h-awn" />
      </div>
      {/* 챗봇: 홈 배경 위에 겹쳐 놓고, "채팅하기"를 누르면 보인다. 입력창도 이 안에 있어서 그때 나타난다 */}
      <div className="h-chat">{children}</div>
    </section>
  )
}
