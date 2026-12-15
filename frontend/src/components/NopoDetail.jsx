// 상세 카드: 노포 카드의 이름이나 "자세히"를 누르면 아래에서 올라오는 화면 (1차 시연 프로토타입과 같은 모양).
// 다른 집을 열면 처음(홈 탭)부터 보이도록 App 이 key 를 노포 id 로 준다.
// /api/nopo 가 주는 노포 객체(docs/api.md)에 있는 사실만 보여 주고, 없는 정보는 줄을 아예 그리지 않는다.
import { useState } from 'react'
import CatIcon from './CatIcon.jsx'
import TimeLine from './TimeLine.jsx'
import { KIND_LABEL, repPhotos } from '../lib/dex.js'
import { eatMin, nowMin, openState, waitEst } from '../lib/time.js'
import { ReviewList } from './Review.jsx'

const TABS = [
  ['home', '홈'],
  ['menu', '메뉴'],
  ['story', '노포 이야기'],
  ['review', '리뷰'],
]
const WALKS = [
  ['sungsimdang', '성심당'],
  ['ballpark', '볼파크'],
  ['daejeon_station', '대전역'],
]

// 받침이 있으면 "을", 없으면 "를"
function eulReul(word) {
  const c = word.charCodeAt(word.length - 1)
  return c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 ? '을' : '를'
}

export default function NopoDetail({ nopo, game, onClose, onSave, toast }) {
  const [tab, setTab] = useState('home')
  const shots = repPhotos(nopo) // 대표 사진: 이용자가 올린 사진 중 팀이 고른 것

  const q = encodeURIComponent(`대전 ${nopo.name}`)
  const ll = `${encodeURIComponent(nopo.name)},${nopo.lat},${nopo.lng}`
  const kakao = nopo.kakao_place_id ? `https://place.map.kakao.com/${nopo.kakao_place_id}` : `https://map.kakao.com/link/search/${q}`
  const baekyeon = nopo.is_baekyeon || nopo.tags?.includes('백년가게')
  const state = openState(nopo)
  const walks = WALKS.filter(([k]) => nopo.walk_min?.[k] != null)
  const price = nopo.good_price?.menu
  const menus = nopo.menus || []

  async function copyLink(e) {
    e.preventDefault()
    try {
      await navigator.clipboard.writeText(kakao)
      toast?.('카카오맵 링크를 복사했어유')
    } catch {
      toast?.('링크를 복사하지 못했어유')
    }
  }

  return (
    <div
      className="pdsheet on"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="pd-in">
        <div className="pd-top">
          <h3>{nopo.name}</h3>
          <button type="button" onClick={() => onSave?.(nopo)}>
            저장
          </button>
          <button type="button" className="pd-x" aria-label="닫기" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="pd-sub">
          {nopo.category} · {nopo.district} {nopo.dong}
          {baekyeon && <span className="pd-b y">백년가게</span>}
          {nopo.hygiene && <span className="pd-b g">{nopo.hygiene}</span>}
          {nopo.good_price && <span className="pd-b r">착한가격</span>}
        </div>
        <div className="pd-ph">
          {['out', 'menu'].map(
            (k) =>
              shots[k] && (
                <div key={k} className="shot">
                  <img src={shots[k]} alt={`${nopo.name} ${KIND_LABEL[k]}`} />
                  <small>대표 사진 · {k === 'out' ? '외부' : '메뉴'}</small>
                </div>
              ),
          )}
          <div>
            <div>
              <b>{nopo.license_year}</b>
              <span>인허가 · {nopo.years}년째</span>
            </div>
          </div>
          <div>
            <CatIcon cat={nopo.category} className="pd-ic" />
            <small>{nopo.menu || nopo.category}</small>
          </div>
        </div>
        <div className="pd-btn">
          <a className="m" href={`https://map.kakao.com/link/to/${ll}`} target="_blank" rel="noopener noreferrer">
            길찾기
          </a>
          <a href={`https://map.kakao.com/link/map/${ll}`} target="_blank" rel="noopener noreferrer">
            지도
          </a>
          <a href="#" onClick={copyLink}>
            링크
          </a>
        </div>
        <div className="pd-tab">
          {TABS.map(([k, label]) => (
            <button key={k} type="button" className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>
              {label}
            </button>
          ))}
        </div>

        {tab === 'home' && (
          <section className="pd-p">
            <div className="pd-box">
              <h4>왜 노포일까</h4>
              {nopo.license_year}년부터 {nopo.dong}에서
              {nopo.menu ? (
                <>
                  {' '}
                  <b>{nopo.menu}</b>
                  {eulReul(nopo.menu)} 팔아 온 집.
                </>
              ) : (
                ' 장사해 온 집.'
              )}
              {baekyeon && ' 백년가게 인증.'}
              {nopo.hygiene === '모범음식점' && ' 대전시 모범음식점.'}
              {nopo.good_price && ' 착한가격업소.'}
            </div>
            <div className="pd-r">
              <i>📍</i>
              <div>{nopo.address}</div>
            </div>
            <div className="pd-r">
              <i>🕒</i>
              <div>
                {nopo.open_hours ? (
                  <>
                    {state && <span className={state[1] ? 'pd-open' : 'pd-close'}>{state[0]}</span>}
                    {state && ' · '}
                    {nopo.open_hours.replace(/\s*-\s*(?=[가-힣])/g, ' · ')}
                    {nopo.closed_days && (
                      <>
                        <br />
                        <small>휴무 {nopo.closed_days}</small>
                      </>
                    )}
                    <small> · 방문 전 확인</small>
                  </>
                ) : (
                  <>
                    영업시간 정보 없음 · 전화로 확인
                    {nopo.closed_days && (
                      <>
                        <br />
                        <small>휴무 {nopo.closed_days}</small>
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
            <div className="pd-r">
              <i>⏱</i>
              <div>
                {game ? (
                  <TimeLine nopo={nopo} game={game} long />
                ) : (
                  <>
                    지금 가면 대기 ~{waitEst(nopo, nowMin())}분 · 식사 ~{eatMin(nopo)}분
                    <br />
                    <small>붐비는 시간(11:30~13:10, 17:30~19:30)엔 대기 ~{waitEst(nopo, 720)}분</small>
                  </>
                )}
                <br />
                <small>업종·유명도·시간대로 어림잡은 값이에유</small>
              </div>
            </div>
            {nopo.parking && (
              <div className="pd-r">
                <i>🅿</i>
                <div>주차 {nopo.parking}</div>
              </div>
            )}
            {price && (
              <div className="pd-r">
                <i>₩</i>
                <div>
                  {price} <small>(착한가격업소 지정 당시 가격)</small>
                </div>
              </div>
            )}
          </section>
        )}

        {tab === 'menu' && (
          <section className="pd-p">
            {menus.length > 0 ? (
              <>
                <ul className="pd-mn">
                  {menus.map((m, i) => (
                    <li key={m.name + i}>
                      <span>
                        {m.name}
                        {m.is_main && <em>대표</em>}
                      </span>
                      {m.price != null && <b>{m.price.toLocaleString('ko-KR')}원</b>}
                    </li>
                  ))}
                </ul>
                <p className="pd-k">
                  메뉴·가격: {nopo.menus_source}
                  {nopo.menus_checked_on && ` (${nopo.menus_checked_on} 확인)`}. 바뀌었을 수 있으니 방문 전 확인해 주셔유.
                </p>
              </>
            ) : (
              <p className="pd-k">메뉴 자료가 아직 없어유. {nopo.menu ? `${nopo.menu} 하는 ` : ''}{nopo.category} 집이에유.</p>
            )}
          </section>
        )}

        {tab === 'story' && (
          <section className="pd-p">
            <span className="pd-since">since {nopo.license_year}</span>
            <p className="pd-k2">
              인허가 기준 {nopo.years}년. {nopo.district} {nopo.dong}에서 같은 자리를 지켜 온 집이에유.
            </p>
            {nopo.tags?.length > 0 && (
              <div className="pd-tg">
                {nopo.tags.map((t) => (
                  <span key={t}>#{t}</span>
                ))}
              </div>
            )}
            {walks.length > 0 && (
              <>
                <h4 className="pd-h4">여기서 걸어서</h4>
                <div className="pd-w">
                  {walks.map(([k, label]) => (
                    <div key={k}>
                      <b>{nopo.walk_min[k]}분</b>
                      {label}
                    </div>
                  ))}
                </div>
              </>
            )}
          </section>
        )}

        {tab === 'review' && (
          <section className="pd-p">
            <ReviewList nopoId={nopo.id} />
            <p className="pd-k2">다른 사람들 리뷰는 각 지도 앱에서 볼 수 있어유.</p>
            <div className="pd-out">
              <a className="nv" href={`https://map.naver.com/p/search/${q}`} target="_blank" rel="noopener noreferrer">
                네이버 리뷰
              </a>
              <a className="kk" href={kakao} target="_blank" rel="noopener noreferrer">
                카카오 리뷰
              </a>
            </div>
          </section>
        )}
      </div>
    </div>
  )
}

