import { useEffect, useState } from 'react'

export default function App() {
  const [health, setHealth] = useState('확인 중...')

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data) => setHealth(`API ${data.status} / DB ${data.db}`))
      .catch(() => setHealth('API 연결 실패'))
  }, [])

  return (
    <main>
      <h1>오늘의 노포</h1>
      <p>{health}</p>
    </main>
  )
}
