// 홈: 날씨 수달 (기획서 MVP 날씨 마스코트). 1차 시연 프로토타입과 같다.
// 대전 날씨는 하루 4번(7·11·17·21시)만 새로 불러와, 같은 시간대엔 누구나 같은 날씨·문구를 본다.
// 마스코트 문구는 날씨 AI가 정해지면 바꾼다. 지금은 날씨별로 정해 둔 음식.
import { useEffect, useMemo, useState } from 'react'
import { useSkin } from '../lib/dex.js'
import { store } from '../lib/shared.js'

const WX = {
  freezing: { img: 'freezing', food: '뜨끈한 국밥', menu: '국밥' },
  cold: { img: 'cold', food: '뜨끈한 칼국수', menu: '칼국수' },
  rain: { img: 'cold', food: '뜨끈한 칼국수', menu: '칼국수' },
  autumn: { img: 'autumn', food: '두루치기에 밥 한 공기', menu: '두루치기' },
  spring: { img: 'spring', food: '백반 한 상', menu: '백반' },
  hot: { img: 'hot', food: '시원한 냉면', menu: '냉면' },
}
const wxKind = (t, rain) =>
  rain && t < 20 ? 'rain' : t <= -3 ? 'freezing' : t <= 7 ? 'cold' : t <= 16 ? 'autumn' : t <= 25 ? 'spring' : 'hot'
function WTXT(c) {
  if (c === 0) return '해가 쨍해유'
  if (c <= 3) return '구름이 꼈어유'
  if (c <= 48) return '안개가 꼈어유'
  if (c <= 67 || (c >= 80 && c <= 82)) return '비가 와유'
  if (c <= 86) return '눈이 와유'
  return '천둥이 쳐유'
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
  const slot = wxSlot()
  const cached = store('wx3')
  if (cached && cached.slot === slot) return cached.data
  const ctl = new AbortController()
  const timer = setTimeout(() => ctl.abort(), 4000)
  try {
    const j = await (await fetch(WX_URL, { signal: ctl.signal })).json()
    const t = Math.round(j.current.temperature_2m)
    const c = j.current.weather_code
    const rain = (c >= 51 && c <= 67) || (c >= 80 && c <= 82)
    const sum = (a) => (a || []).reduce((x, y) => x + (y || 0), 0)
    const pr = sum(j.hourly?.precipitation)
    const sn = sum(j.hourly?.snowfall)
    const data = { t, txt: WTXT(c), kind: wxKind(t, rain), wet: pr >= 1 && sn < 0.5, snowy: sn >= 0.5 }
    store('wx3', { slot, data })
    return data
  } finally {
    clearTimeout(timer)
  }
}

// 달수 인사말. 위에 있을수록 먼저: 오랜만에 온 사람 → 식사 시간 → 평소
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

const CLOUD = 'M22 52h76a18 18 0 0 0 2-36 24 24 0 0 0-44-6 18 18 0 0 0-30 10 16 16 0 0 0-4 32z'
const rnd = (a, b) => a + Math.random() * (b - a)

// 날씨 효과: 눈·비·꽃잎·낙엽·구름 (해는 따로 그림)
function makeFx(fx) {
  const parts = []
  if (fx === 'rain' || fx === 'snow') {
    for (let i = 0; i < 3; i++) {
      parts.push({
        cloud: true,
        dark: fx === 'rain',
        style: { top: `${rnd(14, 30)}%`, animationDuration: `${rnd(50, 80)}s`, animationDelay: `-${rnd(0, 70)}s`, width: `${rnd(110, 170)}px` },
      })
    }
  }
  const n = { snow: 40, rain: 60, petal: 18, leaf: 16, cloud: 5, sun: 0 }[fx]
  for (let i = 0; i < n; i++) {
    if (fx === 'cloud') {
      parts.push({
        cloud: true,
        style: { top: `${rnd(14, 42)}%`, animationDuration: `${rnd(45, 75)}s`, animationDelay: `-${rnd(0, 70)}s`, width: `${rnd(100, 180)}px` },
      })
    } else {
      const dur = fx === 'rain' ? rnd(0.6, 0.9) : fx === 'snow' ? rnd(6, 11) : rnd(8, 13)
      const sz = fx === 'snow' ? rnd(0.6, 1.5) : fx === 'rain' ? rnd(0.8, 1.2) : rnd(0.8, 1.3)
      parts.push({ style: { left: `${rnd(-5, 100)}%`, animationDuration: `${dur}s`, animationDelay: `-${rnd(0, 12)}s`, scale: String(sz) } })
    }
  }
  return parts
}

const ICONS = {
  cloud: <path d="M9 24h15a5 5 0 0 0 0-10 7 7 0 0 0-13-2 5 5 0 0 0-2 12z" fill="#A9B6C0" />,
  rain: (
    <>
      <path d="M9 19h15a5 5 0 0 0 0-10 7 7 0 0 0-13-2 5 5 0 0 0-2 12z" fill="#8C99A3" />
      <path d="M11 23l-2 4M17 23l-2 4M23 23l-2 4" stroke="#1F4FB4" strokeWidth="2" strokeLinecap="round" />
    </>
  ),
  snow: (
    <>
      <path d="M9 19h15a5 5 0 0 0 0-10 7 7 0 0 0-13-2 5 5 0 0 0-2 12z" fill="#B7C4CE" />
      <circle cx="11" cy="25" r="2" fill="#7FA0D6" />
      <circle cx="17" cy="27" r="2" fill="#7FA0D6" />
      <circle cx="23" cy="25" r="2" fill="#7FA0D6" />
    </>
  ),
  sun: (
    <>
      <circle cx="16" cy="16" r="7" fill="#F3C21B" />
      <path d="M16 3v4M16 25v4M3 16h4M25 16h4M7 7l3 3M22 22l3 3M7 25l3-3M22 10l3-3" stroke="#F3B21B" strokeWidth="2.4" strokeLinecap="round" />
    </>
  ),
  petal: (
    <>
      <circle cx="16" cy="16" r="6" fill="#F3C21B" />
      <g fill="#F2A9B9">
        <circle cx="16" cy="7" r="5" />
        <circle cx="25" cy="16" r="5" />
        <circle cx="16" cy="25" r="5" />
        <circle cx="7" cy="16" r="5" />
      </g>
      <circle cx="16" cy="16" r="4" fill="#F3C21B" />
    </>
  ),
  leaf: (
    <>
      <path d="M6 26C6 12 14 6 27 5c0 13-7 21-21 21z" fill="#D9822B" />
      <path d="M6 26L20 12" stroke="#fff" strokeWidth="2" strokeLinecap="round" />
    </>
  ),
}

function monthKind() {
  const m = new Date().getMonth() + 1
  return m <= 2 || m === 12 ? 'cold' : m <= 5 ? 'spring' : m <= 8 ? 'hot' : 'autumn'
}

function fxOf(kind, txt) {
  if (/비가 와/.test(txt) || kind === 'rain') return 'rain'
  if (/눈이 와|눈발/.test(txt) || kind === 'freezing') return 'snow'
  if (kind === 'spring') return 'petal'
  if (kind === 'autumn') return 'leaf'
  if (kind === 'hot' || /해가/.test(txt)) return 'sun'
  return 'cloud'
}

// active: 홈 탭이 보이는 중인지. chatting: "채팅하기"를 눌러 대화 중인지. children: 홈 배경 위에 올릴 챗봇 화면
export default function HomePage({ active, chatting, onChat, children }) {
  const [wx, setWx] = useState(null) // null = 불러오는 중, {fail:true} = 실패
  const [hop, setHop] = useState(false)
  const skin = useSkin() // 도감에서 해금해 입힌 달수 옷. 없으면 날씨에 맞춘 옷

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
  const w = WX[kind]
  const fx = fxOf(kind, txt)
  const parts = useMemo(() => makeFx(fx), [fx])
  const wet = ok && wx.wet && fx !== 'rain'
  const snowy = ok && wx.snowy
  const tail = /상|공기/.test(w.food) ? '어뗘유?' : '한 그릇 어뗘유?'

  return (
    <section className={`view${active ? ' on' : ''} fx-${fx}${chatting ? ' chat' : ''}`} id="v-home">
      <div className="h-scene">
        <div className={`fx fx-${fx}`}>
          {fx === 'sun' && (
            <div className="sun">
              <svg viewBox="0 0 200 200">
                <g stroke="#F3B21B" strokeWidth="6" strokeLinecap="round">
                  {Array.from({ length: 12 }, (_, i) => {
                    const a = (i * Math.PI) / 6
                    return <path key={i} d={`M${100 + 62 * Math.cos(a)} ${100 + 62 * Math.sin(a)}L${100 + 88 * Math.cos(a)} ${100 + 88 * Math.sin(a)}`} />
                  })}
                </g>
                <circle cx="100" cy="100" r="46" fill="#F3C21B" />
              </svg>
            </div>
          )}
          {parts.map((p, i) =>
            p.cloud ? (
              <b key={i} className="cl" style={p.style}>
                <svg viewBox="-6 -22 132 82">
                  <path d={CLOUD} fill={p.dark ? '#8C99A3' : '#fff'} opacity={p.dark ? 0.9 : 0.92} />
                </svg>
              </b>
            ) : (
              <i key={i} style={p.style} />
            ),
          )}
        </div>
        <div className="h-ground">
          {wet && (
            <>
              <i className="pd p1" />
              <i className="pd p2" />
              <i className="pd p3" />
            </>
          )}
          {snowy && (
            <>
              <i className="sp s1" />
              <i className="sp s2" />
              <i className="sp s3" />
            </>
          )}
        </div>
        <div className="h-shadow" />
      </div>

      <div className="h-board">
        <div className="bd">
          <small>오늘의 메뉴</small>
          <b className={w.menu.length > 3 ? 'long' : ''}>{w.menu}</b>
        </div>
        <div className="legs" />
      </div>
      <div className="h-awnwrap">
        <div className="h-awn" />
      </div>
      <div className="h-neon">
        <span>
          <em>영</em>
          <em>업</em>
          <em className="fl">중</em>
        </span>
      </div>
      <button className="h-top" type="button" tabIndex={-1} style={{ cursor: 'default' }} aria-label="대전 지금 날씨">
        <svg className="wi" viewBox="0 0 32 32">
          {ICONS[fx]}
        </svg>
        {t != null ? (
          <>
            <b className="temp">{t}°</b>
            <span>대전 · {txt}</span>
          </>
        ) : (
          <span>대전 날씨</span>
        )}
      </button>

      <div className="h-stage">
        <div className="h-bub">
          {loading ? (
            <span className="dots">
              <i />
              <i />
              <i />
            </span>
          ) : (
            <>
              <p>
                {greeting()}
                <br />
                {t != null ? '이런 날은' : '오늘 같은 날은 딱'}
              </p>
              <b className="food">{w.food}</b>
              <p>{tail}</p>
              {wet && <p className="past">아까 비가 많이 와서 길이 젖었슈. 발밑 물웅덩이 조심혀유.</p>}
              {snowy && fx !== 'snow' && <p className="past">눈이 쌓여서 길이 미끄러워유. 살살 걸어유.</p>}
            </>
          )}
        </div>
        {/* 채팅하기는 날씨와 상관없어서 날씨를 기다리지 않고 흰 말풍선 바로 뒤에 띄운다 */}
        <div className="h-reply">
          <button type="button" onClick={onChat}>
            채팅하기
          </button>
        </div>
        <img
          className={`h-otter${hop ? ' hop' : ''}`}
          src={`/img/${skin || w.img}.png`}
          alt="날씨에 맞춰 옷을 입은 수달"
          onClick={() => {
            setHop(false)
            requestAnimationFrame(() => setHop(true))
          }}
          onAnimationEnd={(e) => {
            if (e.animationName === 'hop') setHop(false)
          }}
        />
      </div>
      {/* 챗봇: 홈 배경 위에 겹쳐 놓고, "채팅하기"를 누르면 보인다. 입력창도 이 안에 있어서 그때 나타난다 */}
      <div className="h-chat">{children}</div>
    </section>
  )
}
