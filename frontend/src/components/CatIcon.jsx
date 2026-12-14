// 업종 음식 그림 (1차 시연 프로토타입에서 직접 그린 SVG, 64x64). 노포지도의 업종 메뉴와 상세 카드에서 쓴다.
// 그림은 이 파일에 적어 둔 고정된 글자라서 그대로 넣어도 안전하다.
const SV = (b) =>
  `<svg viewBox="0 0 64 64" fill="none" stroke="#141414" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">${b}</svg>`
const BOWL = `<path d="M8 33h48c0 12-10.7 21-24 21S8 45 8 33z" fill="#fff"/><path d="M22 54h20"/>`
const KIMBAP = [[32, 20], [19, 41], [45, 41]]
  .map(
    ([x, y]) =>
      `<circle cx="${x}" cy="${y}" r="13" fill="#1F2A22"/><circle cx="${x}" cy="${y}" r="9.5" fill="#fff" stroke-width="1.5"/><rect x="${x - 5}" y="${y - 5}" width="4" height="4" fill="#F3C21B" stroke="none"/><rect x="${x + 1}" y="${y - 5}" width="4" height="4" fill="#E8733A" stroke="none"/><rect x="${x - 5}" y="${y + 1}" width="4" height="4" fill="#6FBF4A" stroke="none"/><rect x="${x + 1}" y="${y + 1}" width="4" height="4" fill="#E86A8A" stroke="none"/>`,
  )
  .join('')

const ICONS = {
  전체: SV(`<ellipse cx="22" cy="18" rx="7" ry="9" fill="#F3C21B"/><path d="M22 27v28"/><path d="M38 10l4 45M46 10l-1 45" stroke-width="3"/>`),
  '밥·국': SV(`<path d="M6 30h6M52 30h6" stroke-width="4"/><path d="M10 28h44v8c0 10-8 18-22 18S10 46 10 36z" fill="#6B3E26"/><path d="M14 40c4 6 10 9 18 9" stroke="#8E5A3C" stroke-width="2"/><ellipse cx="32" cy="28" rx="22" ry="7" fill="#E2552E"/><path d="M22 26h4M30 30h4M38 25h4M42 30h3" stroke="#6FBF4A" stroke-width="3"/><circle cx="27" cy="29" r="2.5" fill="#fff" stroke-width="1.5"/><circle cx="37" cy="27.5" r="2.5" fill="#fff" stroke-width="1.5"/>`),
  고기: SV(`<circle cx="32" cy="34" r="22" fill="#3A3A3A"/><path d="M16 26h32M12 34h40M16 42h32" stroke="#77736B" stroke-width="1.5"/><rect x="17" y="22" width="15" height="22" rx="5" transform="rotate(-18 24 33)" fill="#E07A6B"/><path d="M21 25l4 16" stroke="#fff" stroke-width="2" transform="rotate(-18 24 33)"/><rect x="33" y="24" width="15" height="20" rx="5" transform="rotate(14 40 34)" fill="#C9574A"/><path d="M38 27l2 14" stroke="#fff" stroke-width="2" transform="rotate(14 40 34)"/>`),
  면: SV(`${BOWL}<ellipse cx="32" cy="33" rx="23" ry="4" fill="#FCE38A" stroke-width="2"/><path d="M22 24c-2 4 2 6 0 10M27 25c-2 4 2 6 0 9M32 26c-2 4 2 5 0 8M37 26c-2 3 2 5 0 8" stroke="#E0A800" stroke-width="3"/><path d="M56 8L18 24M58 13L20 27" stroke="#8A5A35" stroke-width="3"/>`),
  // 해산물: 생선구이
  해산물: SV(`<g transform="translate(-3.6 -6.1) scale(1.12)"><path d="M13 35c6-10 20-13 30-7l6-6c2 4 2 9 0 12 2 3 2 8 0 12l-6-6c-10 6-24 3-30-5z" fill="#7FA2C2"/><path d="M15 37c6 5 18 7 28 1" stroke="#5A7C9C" stroke-width="2" fill="#C9D9E6"/><path d="M24 30l4 8M30 29l4 8M36 30l3 7" stroke="#3A3A3A" stroke-width="2"/><circle cx="18" cy="33" r="1.8" fill="#141414" stroke="none"/></g>`),
  중식: SV(`<rect x="6" y="36" width="52" height="17" rx="4" fill="#D9B47A"/><path d="M6 44h52M14 36v17M50 36v17" stroke="#A9824A" stroke-width="2"/><path d="M7 37c0-9 5-13 10-13s10 4 10 13z" fill="#FFF6E0"/><path d="M37 37c0-9 5-13 10-13s10 4 10 13z" fill="#FFF6E0"/><path d="M21 33c0-11 5-16 11-16s11 5 11 16z" fill="#FFF6E0"/><path d="M28 18l2 5M32 17v5M36 18l-2 5M14 25l1 4M47 25l-1 4" stroke-width="2"/>`),
  주점: SV(`<path d="M21 6h8v8c0 3 6 6 6 12v26a3 3 0 0 1-3 3H18a3 3 0 0 1-3-3V26c0-6 6-9 6-12z" fill="#4CAF7A"/><rect x="18" y="32" width="14" height="12" rx="1.5" fill="#fff" stroke-width="2"/><path d="M40 36h14l-2 18H42z" fill="#fff"/><path d="M41 44h12" stroke="#7FB3E0" stroke-width="5"/>`),
  분식: SV(KIMBAP),
  // 제과: 길쭉한 식빵 한 덩어리 (왼쪽 자른 면, 오른쪽으로 윤기 나는 갈색 겉면)
  제과: SV(`<path d="M16 17h34c9 0 12 8 9 13v18a3 3 0 0 1-3 3H20z" fill="#D9822F"/><path d="M24 20c8-1 20-1 28 1" stroke="#F2B266" stroke-width="2.5"/><path d="M31 24c3-2 6-2 9 0M44 24c3-2 6-2 8 0" stroke="#9A5418" stroke-width="2"/><path d="M38 44h.1M46 40h.1M52 45h.1" stroke="#9A5418" stroke-width="2.6"/><path d="M4 51V32c-4-3-2-15 9-15h7c11 0 14 12 9 15v19z" fill="#E9A85A"/><path d="M7.5 48V31c-3-2-1.5-11 6-11h5c7.5 0 9 9 6 11v17z" fill="#FFF1D2" stroke-width="2"/><path d="M12 27h.1M19 26h.1M15 34h.1M11 41h.1M20 41h.1" stroke="#E0B676" stroke-width="2.6"/>`),
}

export default function CatIcon({ cat, className = 'ci' }) {
  return <span className={className} aria-hidden="true" dangerouslySetInnerHTML={{ __html: ICONS[cat] || ICONS['전체'] }} />
}
