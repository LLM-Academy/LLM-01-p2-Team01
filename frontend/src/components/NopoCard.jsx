// 추천 노포 카드 한 장 (기획서 5-2 ④). 설명은 사투리 없이 명사형으로만 적는다.

function formatDistance(item) {
  const { walk_min: minutes, distance_m: meters, distance_from: from } = item
  if (minutes == null) return null
  if (minutes > 30) return `${from.name}에서 도보 이동 어려움`
  const dist = meters >= 1000 ? `${(meters / 1000).toFixed(1)}km` : `${meters}m`
  return `${from.name}에서 약 ${dist}, 도보 ${minutes}분`
}

// 영업시간·휴무: DB에 있는 그대로 보여 주고, 바뀌었을 수 있으니 확인을 권한다
function formatHours(nopo) {
  if (!nopo.open_hours && !nopo.closed_days) return null
  // "11:30~22:00- 점심 마지막 주문 14:30…"처럼 긴 설명은 앞의 시간만 보여 준다
  const open = (nopo.open_hours || '').split(/\s*[-(]\s*(?=[가-힣])/)[0].trim()
  const closed = (nopo.closed_days || '').replace(/※.*/, '').trim()
  const short = closed.length > 16 ? `${closed.slice(0, 16)}…` : closed
  return [open, short && `휴무 ${short}`].filter(Boolean).join(' · ')
}

// 카카오맵 링크: 가게 id가 있으면 가게 페이지, 없으면 이름으로 검색
function kakaoLinks(nopo) {
  const place = nopo.kakao_place_id
    ? `https://place.map.kakao.com/${nopo.kakao_place_id}`
    : `https://map.kakao.com/link/search/${encodeURIComponent(`대전 ${nopo.name}`)}`
  const route = `https://map.kakao.com/link/to/${encodeURIComponent(nopo.name)},${nopo.lat},${nopo.lng}`
  return { place, route }
}

export default function NopoCard({ item, rank }) {
  const { nopo, criterion, reason, widened } = item
  const distance = formatDistance(item)
  const hours = formatHours(nopo)
  const links = kakaoLinks(nopo)

  return (
    <article className="nopo-card">
      {criterion && <p className="nopo-criterion">{criterion.label}</p>}
      <h3 className="nopo-name">
        {rank}. {nopo.name}!
        <span className={`tier tier-${nopo.tier}`}>{nopo.tier}</span>
      </h3>
      <ul className="nopo-facts">
        {nopo.menu ? <li>메뉴: {nopo.menu}</li> : <li>업종: {nopo.category}</li>}
        {nopo.good_price && <li>가격: {nopo.good_price.menu} (착한가격업소, 지정 당시 가격)</li>}
        {nopo.hygiene && <li>위생: {nopo.hygiene === '모범음식점' ? '대전시 모범음식점' : nopo.hygiene}</li>}
        {distance && <li>예상 거리: {distance}</li>}
        <li>업력: 인허가 기준 {nopo.years}년</li>
        <li>위치: {nopo.district} {nopo.dong}</li>
        <li>
          영업: {hours || '정보 없음'} <small className="nopo-note">방문 전 확인</small>
        </li>
        {reason && <li>추천 이유: {reason}</li>}
      </ul>
      {widened && <p className="nopo-widened">조건을 넓혀 찾은 곳 ({widened})</p>}
      <div className="nopo-actions">
        <a href={links.place} target="_blank" rel="noopener noreferrer">
          카카오맵
        </a>
        <a href={links.route} target="_blank" rel="noopener noreferrer">
          길찾기
        </a>
      </div>
    </article>
  )
}
