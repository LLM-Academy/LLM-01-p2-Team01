import { Fragment, useEffect, useRef, useState } from 'react'

// 카드 줄: 옆으로 넘겨 본다. 손으로 밀거나 카드 사이의 화살표를 누른다 (채팅 추천 카드, 코스)
// what: 화면 읽기 프로그램에 읽어 줄 이름 ('이전 집', '다음 코스')
export default function CardRow({ children, what = '집' }) {
  const ref = useRef(null)
  const [at, setAt] = useState(0)
  const n = children.length
  const cards = () => [...ref.current.children].filter((c) => c.className !== 'gap')
  const step = () => cards()[1].offsetLeft - cards()[0].offsetLeft
  const go = (i) => {
    const c = cards()[i]
    ref.current.scrollTo({ left: c.offsetLeft - (ref.current.clientWidth - c.offsetWidth) / 2, behavior: 'smooth' })
  }
  // 카드가 늘면 새로 붙은 카드로 넘어간다 (0장에서 처음 채워질 때는 첫 카드에 그대로 둔다)
  const had = useRef(n)
  useEffect(() => {
    if (had.current && n > had.current) go(n - 1)
    had.current = n
  }, [n])
  return (
    <div className="cards">
      <div className="row" ref={ref} onScroll={(e) => n > 1 && setAt(Math.min(n - 1, Math.round(e.currentTarget.scrollLeft / step())))}>
        {children.map((c, i) => (
          <Fragment key={c.key}>
            {/* 지나온 틈은 앞으로(‹), 아직 안 간 틈은 다음으로(›) */}
            {i > 0 && (
              <div className="gap">
                <button type="button" aria-label={`${i <= at ? '이전' : '다음'} ${what}`} onClick={() => go(i <= at ? i - 1 : i)}>
                  {i <= at ? '‹' : '›'}
                </button>
              </div>
            )}
            {c}
          </Fragment>
        ))}
      </div>
    </div>
  )
}
