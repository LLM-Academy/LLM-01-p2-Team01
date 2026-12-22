// 상세 카드: 노포 카드의 이름이나 "자세히"를 누르면 아래에서 올라오는 화면 (1차 시연 프로토타입과 같은 모양).
// 다른 집을 열면 처음(홈 탭)부터 보이도록 App 이 key 를 노포 id 로 준다.
// /api/nopo 가 주는 노포 객체(docs/api.md)에 있는 사실만 보여 주고, 없는 정보는 줄을 아예 그리지 않는다.
import { useLayoutEffect, useRef, useState } from 'react'
import CatIcon from './CatIcon.jsx'
import Ico from './Ico.jsx'
import { KIND_LABEL, useNopoPhotos } from '../lib/dex.js'
import { useLike } from '../lib/me.js'
import { kakaoWalk } from '../lib/shared.js'
import { eatMin, nowMin, openState, waitEst } from '../lib/time.js'
import { ReviewList } from './Review.jsx'

const TABS = [
  ['home', '홈'],
  ['menu', '메뉴'],
  ['photo', '사진'],
  ['review', '리뷰'],
]

export default function NopoDetail({ nopo, game, onClose, onSave, toast }) {
  const [tab, setTab] = useState('home')
  const like = useLike(nopo.id) // 카드 목록의 하트와 같은 값 (찜한 사람 수, 내가 찜했는지)
  // 처음 열린 홈 탭의 높이로 창 높이를 고정한다. 메뉴처럼 내용이 긴 탭을 눌러도 창이 위로 커지지 않고 안에서 스크롤된다
  const box = useRef(null)
  useLayoutEffect(() => {
    const el = box.current
    if (el) el.style.height = `${el.offsetHeight}px`
  }, [])
  const shots = useNopoPhotos(nopo) // 이용자들이 도감에 올린 사진 모두
  const [big, setBig] = useState(null) // 사진 탭에서 크게 보는 사진의 순서. null 이면 닫힘
  const shot = big != null ? shots[big] : null

  const q = encodeURIComponent(`대전 ${nopo.name}`)
  const naver = `https://map.naver.com/p/search/${q}`
  const kakao = nopo.kakao_place_id ? `https://place.map.kakao.com/${nopo.kakao_place_id}` : `https://map.kakao.com/link/search/${q}`
  const baekyeon = nopo.is_baekyeon || nopo.tags?.includes('백년가게')
  const closed = (/연중무휴/.test(nopo.closed_days) ? '' : '휴무 ') + (nopo.closed_days || '').replace(/\s*※/, ' ※') // "휴무 연중무휴"가 되지 않게
  const state = openState(nopo)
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
      <div className="pd-in" ref={box}>
        <div className="pd-top">
          <h3>{nopo.name}</h3>
          {/* 카드 목록(NopoCard)과 같은 하트: 왼쪽에 찜 수, 다시 누르면 찜을 뺀다 */}
          <button type="button" className={`heart${like.saved ? ' on' : ''}`} aria-label={`${like.saved ? '찜함' : '찜하기'}, ${like.likes}명이 찜함`} onClick={() => onSave?.(nopo, !like.saved)}>
            <i>{like.likes}</i>
            {like.saved ? '♥' : '♡'}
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
        {/* 맨 앞은 연도와 메뉴를 한 카드에, 그 뒤로 손님 사진을 옆으로 넘겨 본다 */}
        <div className={`pd-ph${shots.length ? ' has' : ''}`}>
          <div className="info">
            <div>
              <b>{nopo.license_year}</b>
              <span>인허가 · {nopo.years}년째</span>
            </div>
            <div className="mn">
              <CatIcon cat={nopo.category} className="pd-ic" />
              <span>{nopo.menu || nopo.category}</span>
            </div>
          </div>
          {shots.map((s, i) => (
            <div key={`${s.kind}${i}`} className="shot">
              <img src={s.url} alt={`${nopo.name} ${KIND_LABEL[s.kind]}`} loading={i > 2 ? 'lazy' : undefined} />
              <small>손님 사진 · {s.kind === 'out' ? '외부' : '메뉴'}</small>
            </div>
          ))}
        </div>
        <div className="pd-btn">
          <a className="m" href={kakaoWalk([{ n: nopo.name, lat: nopo.lat, lng: nopo.lng }])} target="_blank" rel="noopener noreferrer">
            길찾기
          </a>
          <a href={kakao} target="_blank" rel="noopener noreferrer">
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
            <div className="pd-r">
              <Ico name="pin" />
              <div>{nopo.address}</div>
            </div>
            <div className="pd-r">
              <Ico name="clock" />
              <div>
                {nopo.open_hours ? (
                  <>
                    {state && <span className={state[1] ? 'pd-open' : 'pd-close'}>{state[0]}</span>}
                    {state && ' · '}
                    {nopo.open_hours.replace(/\s*-\s*(?=[가-힣])/g, ' · ')}
                    {nopo.closed_days && (
                      <>
                        <br />
                        <small>{closed}</small>
                      </>
                    )}
                    <small> · 방문 전 확인</small>
                  </>
                ) : (
                  <>
                    영업시간 정보 없음 ·{' '}
                    <a href={kakao} target="_blank" rel="noopener noreferrer">
                      카카오맵에서 전화번호 보기
                    </a>
                    {nopo.closed_days && (
                      <>
                        <br />
                        <small>{closed}</small>
                      </>
                    )}
                  </>
                )}
              </div>
            </div>
            {/* 경기 시간 계산은 추천 카드에 이미 나오므로 여기서 되풀이하지 않는다 */}
            {!game && (
              <div className="pd-r">
                <Ico name="wait" />
                <div>
                  지금 가면 대기 ~{waitEst(nopo, nowMin())}분 · 식사 ~{eatMin(nopo)}분
                  <br />
                  <small>붐비는 시간(11:30~13:10, 17:30~19:30)엔 대기 ~{waitEst(nopo, 720)}분</small>
                  <br />
                  <small>업종·유명도·시간대로 어림잡은 값이에유</small>
                </div>
              </div>
            )}
            {nopo.parking && (
              <div className="pd-r">
                <Ico name="parking" />
                <div>주차 {nopo.parking}</div>
              </div>
            )}
            {price && (
              <div className="pd-r">
                <Ico name="won" />
                <div>
                  {price} <small>(착한가격업소 지정 당시 가격)</small>
                </div>
              </div>
            )}
            {nopo.tags?.length > 0 && (
              <div className="pd-tg">
                {nopo.tags.map((t) => (
                  <span key={t}>#{t}</span>
                ))}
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

        {tab === 'photo' && (
          <section className="pd-p">
            {shots.length > 0 ? (
              <div className="pd-grid">
                {shots.map((s, i) => (
                  <button key={s.url} type="button" aria-label={`${KIND_LABEL[s.kind]} 크게 보기`} onClick={() => setBig(i)}>
                    <img src={s.url} alt="" loading="lazy" />
                    <small>{s.kind === 'out' ? '외부' : '메뉴'}</small>
                  </button>
                ))}
              </div>
            ) : (
              <p className="pd-k">아직 올라온 사진이 없어유. 도감에서 카드를 받을 때 사진을 올리면 여기에 모여유.</p>
            )}
          </section>
        )}

        {tab === 'review' && (
          <section className="pd-p">
            <ReviewList nopoId={nopo.id} />
            <p className="pd-k2">다른 사람들 리뷰는 각 지도 앱에서 볼 수 있어유.</p>
            <div className="pd-out">
              <a className="nv" href={naver} target="_blank" rel="noopener noreferrer">
                네이버 리뷰
              </a>
              <a className="kk" href={kakao} target="_blank" rel="noopener noreferrer">
                카카오 리뷰
              </a>
            </div>
          </section>
        )}
      </div>
      {shot && (
        <div className="pd-big" role="dialog" aria-modal="true" aria-label="사진 크게 보기" onClick={(e) => e.target === e.currentTarget && setBig(null)}>
          <button type="button" className="x" aria-label="사진 닫기" autoFocus onClick={() => setBig(null)}>
            ✕
          </button>
          <img src={shot.url} alt={`${nopo.name} ${KIND_LABEL[shot.kind]}`} />
          <div>
            <button type="button" aria-label="앞 사진" disabled={big === 0} onClick={() => setBig(big - 1)}>
              ‹
            </button>
            <span>
              손님 사진 · {shot.kind === 'out' ? '외부' : '메뉴'} · {big + 1}/{shots.length}
            </span>
            <button type="button" aria-label="다음 사진" disabled={big === shots.length - 1} onClick={() => setBig(big + 1)}>
              ›
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

