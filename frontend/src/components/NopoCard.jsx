// 추천 노포 카드 한 장 (기획서 5-2 ④). 설명은 사투리 없이 명사형으로만 적는다.

function formatDistance(item) {
  const { walk_min: minutes, distance_m: meters, distance_from: from } = item
  if (minutes == null) return null
  if (minutes > 30) return `${from.name}에서 도보 이동 어려움`
  const dist = meters >= 1000 ? `${(meters / 1000).toFixed(1)}km` : `${meters}m`
  return `${from.name}에서 약 ${dist}, 도보 ${minutes}분`
}

export default function NopoCard({ item, rank }) {
  const { nopo, criterion, reason, widened } = item
  const distance = formatDistance(item)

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
        {reason && <li>추천 이유: {reason}</li>}
      </ul>
      {widened && <p className="nopo-widened">조건을 넓혀 찾은 곳 ({widened})</p>}
    </article>
  )
}
