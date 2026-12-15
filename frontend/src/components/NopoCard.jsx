// 노포 카드 한 장: 1차 시연 프로토타입의 "차림표" 모양 (기획서 5-2 ④).
// 설명은 사투리 없이 명사형으로만 적고, DB에 있는 사실만 보여 준다.

import TimeLine from './TimeLine.jsx'
import { api, setLike, useLike, useMe } from '../lib/me.js'

// 기준 → 카드 색 (프로토타입: 걷기 파랑, 가격 빨강, 위생 초록, 메뉴 노랑)
const KIND = { distance: 'walk', price: 'price', hygiene: 'clean', menu: 'menu', years: 'old' }

// 영업시간·휴무: 긴 설명은 앞의 시간만, 휴무는 16자까지
function formatHours(nopo) {
  const open = (nopo.open_hours || '').split(/\s*[-(]\s*(?=[가-힣])/)[0].trim()
  const closed = (nopo.closed_days || '').replace(/※.*/, '').trim()
  const short = closed.length > 16 ? `${closed.slice(0, 16)}…` : closed
  return [open || '정보 없음', short].filter(Boolean).join(' · ')
}

// 카카오맵 링크: 가게 id가 있으면 가게 페이지, 없으면 이름으로 검색
function kakaoLinks(nopo) {
  const place = nopo.kakao_place_id
    ? `https://place.map.kakao.com/${nopo.kakao_place_id}`
    : `https://map.kakao.com/link/search/${encodeURIComponent(`대전 ${nopo.name}`)}`
  const route = `https://map.kakao.com/link/to/${encodeURIComponent(nopo.name)},${nopo.lat},${nopo.lng}`
  return { place, route }
}

// thumb: 대표 사진. 있으면 이름과 저장(하트)·도장 사이에 작게 보여 준다
// heart: 저장을 하트로 둔다. 노포지도는 카드 위쪽(아래 줄은 "자세히"만),
// lowHeart(챗봇)면 점선 바로 밑 오른쪽에 두고 아래 줄은 "자세히·길찾기" 두 칸
// onDetail: 이름이나 "자세히"를 누르면 상세 카드를 연다. game: 경기 시각(분)이 있으면 "시간 계산" 줄을 더한다
export default function NopoCard({ nopo, label, criterion, why, distance, no, saved, onSave, onDetail, game, heart, thumb, lowHeart }) {
  const links = kakaoLinks(nopo)
  const price = nopo.good_price?.menu ? nopo.good_price.menu.split('/')[0].trim() : null
  const hygiene = nopo.hygiene === '모범음식점' ? '대전시 모범음식점' : nopo.hygiene
  // 찜: 하트 옆 숫자(찜한 사람 수)는 /api/likes, 누르면 로그인한 사람만 /api/favorites 에 저장
  const { me, needLogin } = useMe()
  const like = useLike(nopo.id)
  const on = like.saved || (!me && saved)
  async function toggle() {
    if (!me) return needLogin ? needLogin() : onSave?.(nopo)
    try {
      const r = await api(`/favorites/${nopo.id}`, { method: like.saved ? 'DELETE' : 'POST' })
      setLike(nopo.id, { likes: r.likes, saved: r.on })
      onSave?.(nopo, r.on)
    } catch {
      /* 실패하면 숫자를 그대로 둔다 */
    }
  }

  const heartBtn = heart && (
    <button type="button" className={`heart${on ? ' on' : ''}`} aria-label={`${on ? '찜함' : '찜하기'}, ${like.likes}명이 찜함`} onClick={toggle}>
      {on ? '♥' : '♡'}
      <i>{like.likes}</i>
    </button>
  )

  return (
    <article className={`card k-${KIND[criterion] || 'x'}`}>
      {no != null && <p className="no">{no}</p>}
      {!lowHeart && heartBtn}
      <p className="crit">{label}</p>
      <div className={`sign${thumb ? ' has-th' : ''}`}>
        <div>
          <p className={`nm${onDetail ? ' link' : ''}`} onClick={() => onDetail?.(nopo)}>
            {nopo.name}
          </p>
          <p className="meta">
            {nopo.category}
            {nopo.tags?.includes('백년가게') ? ' · 백년가게' : ''}
          </p>
        </div>
        {thumb && <img className="th" src={thumb} alt="대표 사진" onClick={() => onDetail?.(nopo)} />}
        <div className="stamp">
          <b>{nopo.license_year}</b>
          <small>인허가</small>
        </div>
      </div>
      <div className="dlw">
      {lowHeart && heartBtn}
      <dl>
        {nopo.menu ? (
          <>
            <dt>메뉴</dt>
            <dd>{nopo.menu}</dd>
          </>
        ) : (
          <>
            <dt>업종</dt>
            <dd>{nopo.category}</dd>
          </>
        )}
        {nopo.good_price && (
          <>
            <dt>가격</dt>
            <dd className="price">
              {price || '착한가격업소'} <small>(착한가격업소, 지정 당시 가격)</small>
            </dd>
          </>
        )}
        {hygiene && (
          <>
            <dt>위생</dt>
            <dd>{hygiene}</dd>
          </>
        )}
        {distance && (
          <>
            <dt>예상 거리</dt>
            <dd>{distance}</dd>
          </>
        )}
        <dt>업력</dt>
        <dd>인허가 기준 {nopo.years}년</dd>
        <dt>위치</dt>
        <dd>
          {nopo.district} {nopo.dong}
        </dd>
        <dt>영업</dt>
        <dd>
          {formatHours(nopo)} <small>방문 전 확인</small>
        </dd>
        {game != null && (
          <>
            <dt>시간 계산</dt>
            <dd>
              <TimeLine nopo={nopo} game={game} />
            </dd>
          </>
        )}
        {why && (
          <>
            <dt>추천 이유</dt>
            <dd className="why">{why}</dd>
          </>
        )}
      </dl>
      </div>
      <div className={`act${lowHeart ? ' two' : heart ? ' one' : ''}`}>
        {onDetail ? (
          <button type="button" onClick={() => onDetail(nopo)}>
            자세히
          </button>
        ) : (
          <a href={links.place} target="_blank" rel="noopener noreferrer">
            카카오맵
          </a>
        )}
        {(!heart || lowHeart) && (
          <a href={links.route} target="_blank" rel="noopener noreferrer">
            길찾기
          </a>
        )}
        {!heart && (
          <>
            <button type="button" className={`sv${on ? ' on' : ''}`} aria-label={`${on ? '찜함' : '찜하기'}, ${like.likes}명이 찜함`} onClick={toggle}>
              {on ? '♥' : '♡'} {like.likes}
            </button>
          </>
        )}
      </div>
    </article>
  )
}
