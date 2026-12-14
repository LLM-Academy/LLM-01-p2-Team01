// 도감 카드: 이용자가 찍은 사진에 씌우는 수집 카드 모양 액자(프레임).
// 위에서부터 이름·업력 / 사진 창 / 한 줄 정보 / 대표 메뉴·태그 / 번호·날짜·별.
// 등급(일반·희귀·전설·한정판)에 따라 테두리 색이 바뀌고, 전설은 빛이 지나간다.
// kind: 'out' 외부 사진 | 'menu' 메뉴 사진. photo 가 없으면 "사진 자리" 그림을 보여 준다.
// 크기는 글자 크기(em)로만 잡아서, 목록의 작은 카드와 크게 보기 카드가 같은 모양이다.
import CatIcon from './CatIcon.jsx'
import { KIND_LABEL } from '../lib/dex.js'

const STARS = { 일반: 1, 희귀: 2, 전설: 3, 한정판: 3 }

// 가게 외부 사진 자리 그림 (직접 그린 SVG)
const SHOP =
  '<svg viewBox="0 0 64 64" fill="none" stroke="#141414" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M10 26v28h44V26" fill="#fff"/><path d="M6 14h52l-3 12H9z" fill="#17784A"/><path d="M19 14l-2 12M32 14v12M45 14l2 12" stroke="#fff" stroke-width="2"/><rect x="16" y="33" width="14" height="12" fill="#CFE3F5"/><rect x="37" y="33" width="11" height="21" fill="#8A5A35"/><path d="M45 44h.1" stroke-width="3"/></svg>'

const day = (iso) => {
  const d = new Date(iso)
  return `${d.getFullYear()}.${d.getMonth() + 1}.${d.getDate()}`
}

export default function DexCard({ nopo, kind = 'out', photo, date, big, locked, onClick }) {
  const Tag = onClick ? 'button' : 'div'
  return (
    <Tag type={onClick ? 'button' : undefined} className={`tc t-${nopo.tier}${big ? ' big' : ''}${locked ? ' lock' : ''}`} onClick={onClick}>
      <div className="tc-in">
        <div className="tc-hd">
          <b>{nopo.name}</b>
          <span>
            <small>업력</small>
            {nopo.years}
          </span>
        </div>
        <div className="tc-ph">
          {photo ? (
            <img src={photo} alt={`${nopo.name} ${KIND_LABEL[kind]}`} />
          ) : locked ? (
            <span className="tc-q">?</span>
          ) : (
            <span className="tc-empty">
              {kind === 'menu' ? <CatIcon cat={nopo.category} className="tc-ic" /> : <span className="tc-ic" aria-hidden="true" dangerouslySetInnerHTML={{ __html: SHOP }} />}
              <small>{KIND_LABEL[kind]}은 등록하지 않았어유</small>
            </span>
          )}
          <span className="tc-tier">{nopo.tier}</span>
          <span className="tc-kind">{kind === 'menu' ? '메뉴' : '외부'}</span>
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
