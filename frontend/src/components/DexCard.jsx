// 도감 카드: 수집 카드 모양. 앞면에는 달수가, 뒷면에는 이용자가 올린 메뉴 사진(없으면 가게 사진)이 들어간다.
// 등급(일반·희귀·전설·한정판)에 따라 테두리 색이 바뀌고, 전설은 빛이 지나간다.
// special: 그 도감(책)의 스페셜 달수 카드. 그림은 나중에 새로 그릴 예정이라 지금은 기본 달수에 무지개 테두리만 두른다.
// 크기는 글자 크기(em)로만 잡아서, 목록의 작은 카드와 크게 보기 카드가 같은 모양이다.
import { avatar } from '../lib/shared.js'

const STARS = { 일반: 1, 희귀: 2, 전설: 3, 한정판: 3 }

const day = (iso) => {
  const d = new Date(iso)
  return `${d.getFullYear()}.${d.getMonth() + 1}.${d.getDate()}`
}

// 앞면
export default function DexCard({ nopo, date, big, locked, special, onClick }) {
  const Tag = onClick ? 'button' : 'div'
  const sp = special && !locked
  return (
    <Tag type={onClick ? 'button' : undefined} className={`tc t-${nopo.tier}${big ? ' big' : ''}${locked ? ' lock' : ''}${sp ? ' sp' : ''}`} onClick={onClick}>
      <div className="tc-in">
        <div className="tc-hd">
          <b>{nopo.name}</b>
          <span>
            <small>업력</small>
            {nopo.years}
          </span>
        </div>
        <div className="tc-ph">
          {locked ? <span className="tc-q">?</span> : <img className="tc-otter" src={avatar(false)} alt={sp ? '스페셜 달수' : '달수'} />}
          <span className="tc-tier">{nopo.tier}</span>
          {sp && <span className="tc-sp">✦ 스페셜</span>}
        </div>
        <p className="tc-line">
          {nopo.category} · {nopo.district} {nopo.dong} · 인허가 {nopo.license_year}
        </p>
        <div className="tc-mv">
          <small>대표 메뉴</small>
          <b>{nopo.menu || nopo.category}</b>
        </div>
        <p className="tc-tags">
          {(nopo.tags || [])
            .slice(0, big ? 5 : 2)
            .map((t) => `#${t}`)
            .join(' ')}
        </p>
        <div className="tc-ft">
          <span>No.{String(nopo.id).padStart(3, '0')}</span>
          <span>{locked ? '눌러서 등록' : date ? `${day(date)} 다녀옴` : ''}</span>
          <span className="tc-st">{'★'.repeat(STARS[nopo.tier] || 1)}</span>
        </div>
      </div>
    </Tag>
  )
}

// 뒷면: 메뉴 사진이 크게, 가게(외부) 사진은 귀퉁이에 작게. 가게 사진만 있으면 그걸 크게. photos = { out, menu }
export function DexCardBack({ nopo, photos = {}, date, big }) {
  const kind = photos.menu || !photos.out ? '메뉴 사진' : '가게 사진'
  const main = photos.menu || photos.out
  return (
    <div className={`tc back t-${nopo.tier}${big ? ' big' : ''}`}>
      <div className="tc-in">
        <div className="tc-hd">
          <b>{nopo.name}</b>
          <span className="tc-side">뒷면</span>
        </div>
        <div className="tc-ph tall">
          {main ? <img src={main} alt={`${nopo.name} ${kind}`} /> : <span className="tc-none">사진이 없어유</span>}
          {photos.menu && photos.out && (
            <span className="tc-inset">
              <img src={photos.out} alt={`${nopo.name} 가게 사진`} />
              <small>가게</small>
            </span>
          )}
          <span className="tc-kind">{kind}</span>
        </div>
        <div className="tc-mv">
          <small>대표 메뉴</small>
          <b>{nopo.menu || nopo.category}</b>
        </div>
        <div className="tc-ft">
          <span>No.{String(nopo.id).padStart(3, '0')}</span>
          <span>{date ? `${day(date)} 다녀옴` : ''}</span>
          <span className="tc-st">{'★'.repeat(STARS[nopo.tier] || 1)}</span>
        </div>
      </div>
    </div>
  )
}
