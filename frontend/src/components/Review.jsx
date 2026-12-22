// 별점·후기. 쓰기는 도감 카드를 받을 때만(ReviewFields), 상세 화면 리뷰 탭은 보기만(ReviewList).
// 서버도 다녀온 집(card)이 아니면 별점을 받지 않는다.
import { useEffect, useState } from 'react'
import { api, useMe } from '../lib/me.js'
import { SAMPLES } from '../lib/sampleReviews.js'

function useReviews(nopoId) {
  const { me } = useMe()
  const [data, setData] = useState(null)
  useEffect(() => {
    api(`/reviews/${nopoId}`)
      .then(setData)
      .catch(() => setData({ avg: null, count: 0, items: [], mine: null }))
  }, [nopoId, me?.id])
  return data
}

export function ReviewList({ nopoId }) {
  const data = useReviews(nopoId)
  if (!data) return null
  return (
    <div className="rv">
      <p className="rv-avg">
        {data.avg != null ? <><b>★ {data.avg.toFixed(1)}</b> 후기 {data.count}개</> : '아직 별점이 없어유.'}
      </p>
      <p className="rv-hint">후기는 도감에서 카드를 받을 때 쓸 수 있어유.</p>
      {data.items.map((r, i) => (
        <div key={i} className="rv-item">
          <b>{'★'.repeat(r.stars)}</b> <span>{r.nickname}{r.mine ? ' (나)' : ''} · {r.date}</span>
          {r.body && <p>{r.body}</p>}
        </div>
      ))}
      {SAMPLES[nopoId]?.map(([stars, body]) => (
        <div key={body} className="rv-item">
          <b>{'★'.repeat(stars)}</b> <em className="rv-ex">예시</em>
          <p>{body}</p>
        </div>
      ))}
    </div>
  )
}

// 별점과 글을 적는 칸. 저장은 카드를 받을 때 도감 화면이 한다
export function ReviewFields({ stars, body, onStars, onBody }) {
  return (
    <div className="rv">
      <div className="rv-stars" role="radiogroup" aria-label="내 별점">
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} type="button" role="radio" aria-checked={stars === n} aria-label={`${n}점`}
            className={n <= stars ? 'on' : ''} onClick={() => onStars(stars === n ? 0 : n)}>★</button>
        ))}
      </div>
      <textarea className="rv-in" maxLength={200} rows={3} aria-label="후기" placeholder="어땠어유? 맛이나 분위기를 적어 줘유 (200자까지)"
        value={body} onChange={(e) => onBody(e.target.value)} />
    </div>
  )
}
