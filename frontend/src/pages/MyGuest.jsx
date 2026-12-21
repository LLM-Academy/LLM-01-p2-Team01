// 로그인 전 마이페이지: 로그인 안내 + "로그인 없이 미리 보기".
// 미리 보기는 진짜 마이페이지(MyPage)를 그대로 쓰고, 서버 대신 예시 데이터(mocks/my.json, book.json)를 넣는다.
// 그래서 마이페이지 디자인이 바뀌면 예시 화면도 같이 바뀐다. 예시에서는 저장·삭제가 되지 않는다.
import { useEffect, useMemo, useState } from 'react'
import MyPage from './MyPage.jsx'
import book from '../mocks/book.json'
import mock from '../mocks/my.json'
import { MeContext, setDemoApi } from '../lib/me.js'
import { useNopo } from '../lib/shared.js'

const HIDDEN = ['영업확인필요', '전화확인필요'] // 취향에 쓰지 않는 태그 (backend/app/services/me.py 와 같음)
const isArea = (t) => t.endsWith('근처') || t === '대전외곽'

// 예시 사람 한 명의 마이페이지 자료. 모양은 docs/api.md "마이페이지"와 같다
function makeDemo(list) {
  const byId = new Map(list.map((n) => [n.id, n]))
  const cardAt = Object.fromEntries(book.cards.map((c) => [c.nopo_id, c.acquired_at]))
  const favs = book.favorites.filter((id) => byId.has(id))
  const visited = Object.keys(cardAt).map(Number).filter((id) => byId.has(id)).sort((a, b) => new Date(cardAt[b]) - new Date(cardAt[a]))
  const row = (id) => ({
    ...byId.get(id),
    tags: byId.get(id).tags.filter((t) => !HIDDEN.includes(t)),
    likes: favs.includes(id) ? 1 : 0,
    saved: favs.includes(id),
    visited: visited.includes(id),
    reviewed: false,
    saved_at: cardAt[id] || null,
  })
  // 취향 점수: 찜·다녀온 곳의 태그 2점, 고른 태그 3점 (서버와 같은 규칙)
  const score = {}
  for (const id of [...favs, ...visited]) for (const t of row(id).tags) score[t] = (score[t] || 0) + 2
  for (const t of mock.pref.tags) score[t] = (score[t] || 0) + 3
  const ranked = Object.entries(score).map(([tag, s]) => ({ tag, score: s })).sort((a, b) => b.score - a.score)
  const food = ranked.filter((t) => !isArea(t.tag))
  const count = {}
  for (const n of list) for (const t of n.tags) if (!HIDDEN.includes(t)) count[t] = (count[t] || 0) + 1
  const options = Object.entries(count).map(([tag, c]) => ({ tag, count: c })).sort((a, b) => b.count - a.count)
  const counts = { favorites: favs.length, visited: visited.length, history: mock.history.length, courses: mock.courses.length }

  return {
    me: {
      id: 0,
      nickname: mock.nickname,
      provider: mock.provider,
      joined: mock.joined,
      days: Math.floor((Date.now() - new Date(mock.joined)) / 86400000) + 1,
      avatar_url: null,
      counts,
      pref: mock.pref,
      taste: {
        label: `${food.slice(0, 2).map((t) => `#${t.tag}`).join(' · ')} 파`,
        tags: food.slice(0, 12),
        areas: ranked.filter((t) => isArea(t.tag)).slice(0, 5),
        based_on: { ...counts, pref_tags: mock.pref.tags.length },
      },
    },
    replies: {
      '/favorites': favs.map(row),
      '/cards': visited.map(row),
      '/me/history': mock.history.map((h) => ({ ...h, nopo: h.nopo_ids.filter((id) => byId.has(id)).map(row) })),
      '/me/courses': mock.courses,
      '/me/pref/options': { tags: options.filter((t) => !isArea(t.tag)), areas: options.filter((t) => isArea(t.tag)) },
    },
  }
}

function Preview({ needLogin, toast, onClose, openDetail }) {
  const { list, error } = useNopo()
  const demo = useMemo(() => (list ? makeDemo(list) : null), [list])
  const [ready, setReady] = useState(false) // 예시 답을 걸어 둔 뒤에 마이페이지를 그린다
  useEffect(() => {
    if (!demo) return
    setDemoApi((path, method) => {
      if (method !== 'GET') throw new Error('예시 화면이라 바뀌지 않아유. 로그인하면 쓸 수 있어유')
      return demo.replies[path] // 없는 주소(후기 보기 등)는 서버에 그대로 묻는다
    })
    setReady(true)
    return () => setDemoApi(null)
  }, [demo])
  const ctx = useMemo(() => ({ me: demo?.me, setMe: () => {}, refreshMe: async () => {}, needLogin, toast }), [demo, needLogin, toast])

  return (
    <>
      <div className="pv-note my-pv">
        <span>
          <b>예시 화면이에유.</b> 로그인하면 내 기록으로 채워져유.
        </span>
        <button type="button" onClick={onClose}>
          닫기
        </button>
      </div>
      {demo && ready ? (
        <MeContext.Provider value={ctx}>
          <MyPage toast={toast} openDetail={openDetail} />
        </MeContext.Provider>
      ) : (
        <p className="muted pad">{error ? '예시 화면을 못 불러왔어유.' : '불러오는 중…'}</p>
      )}
    </>
  )
}

export default function MyGuest({ needLogin, toast, openDetail }) {
  const [preview, setPreview] = useState(false)
  if (preview) return <Preview needLogin={needLogin} toast={toast} openDetail={openDetail} onClose={() => setPreview(false)} />
  return (
    <div className="me-login">
      <p>로그인하면 찜, 도감, 추천 기록을 볼 수 있어유.</p>
      <button type="button" className="login" onClick={needLogin}>
        로그인하기
      </button>
      <button type="button" className="login preview" onClick={() => setPreview(true)}>
        로그인 없이 미리 보기
      </button>
    </div>
  )
}
