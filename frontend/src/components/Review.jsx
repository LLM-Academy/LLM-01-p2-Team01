// 별점·후기. 남기기는 마이페이지 "다녀온 곳"에서만(ReviewEditor), 상세 화면 리뷰 탭은 보기만(ReviewList).
// 서버도 다녀온 집(card)이 아니면 별점을 받지 않는다.
import { useEffect, useState } from 'react'
import { api, useMe } from '../lib/me.js'

function useReviews(nopoId) {
  const { me } = useMe()
  const [data, setData] = useState(null)
  useEffect(() => {
    api(`/reviews/${nopoId}`)
      .then(setData)
      .catch(() => setData({ avg: null, count: 0, items: [], mine: null }))
  }, [nopoId, me?.id])
  return [data, setData]
}

export function ReviewList({ nopoId }) {
  const [data] = useReviews(nopoId)
  if (!data) return null
  return (
    <div className="rv">
      <p className="rv-avg">
        {data.avg != null ? <><b>★ {data.avg.toFixed(1)}</b> 후기 {data.count}개</> : '아직 별점이 없어유.'}
      </p>
      <p className="rv-hint">별점은 다녀온 분만 마이페이지 "다녀온 곳"에서 남길 수 있어유.</p>
      {data.items.map((r, i) => (
        <div key={i} className="rv-item">
          <b>{'★'.repeat(r.stars)}</b> <span>{r.nickname}{r.mine ? ' (나)' : ''} · {r.date}</span>
          {r.body && <p>{r.body}</p>}
        </div>
      ))}
    </div>
  )
}

export function ReviewEditor({ nopoId, toast, onDone }) {
  const [data, setData] = useReviews(nopoId)
  const [stars, setStars] = useState(0)
  const [body, setBody] = useState('')
  useEffect(() => {
    setStars(data?.mine?.stars || 0)
    setBody(data?.mine?.body || '')
  }, [data?.mine])

  async function save() {
    if (!stars) return toast?.('별을 먼저 눌러 줘유')
    try {
      setData(await api(`/reviews/${nopoId}`, { method: 'PUT', body: { stars, body } }))
      toast?.(stars <= 2 ? '알겠슈. 이 집은 다음부터 추천 안 할게유' : '고마워유. 다음 추천에 반영할게유')
      onDone?.(stars)
    } catch (e) {
      toast?.(e.message)
    }
  }
  async function remove() {
    try {
      setData(await api(`/reviews/${nopoId}`, { method: 'DELETE' }))
      toast?.('후기를 삭제했어유')
      onDone?.(0)
    } catch (e) {
      toast?.(e.message)
    }
  }

  if (!data) return null
  return (
    <div className="rv">
      <div className="rv-stars" role="radiogroup" aria-label="내 별점">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n}점`}
            className={n <= stars ? 'on' : ''} onClick={() => setStars(n)}>★</button>
        ))}
      </div>
      <textarea className="rv-in" maxLength={200} rows={2} placeholder="한 줄 후기 (선택, 200자까지)"
        value={body} onChange={(e) => setBody(e.target.value)} />
      <div className="rv-act">
        <button type="button" className="rv-save" onClick={save}>{data.mine ? '수정하기' : '남기기'}</button>
        {data.mine && <button type="button" className="rv-del" onClick={remove}>삭제하기</button>}
      </div>
      <p className="rv-hint">2점 이하는 다시 추천하지 않고, 4점 이상은 비슷한 집을 더 추천해유.</p>
    </div>
  )
}
