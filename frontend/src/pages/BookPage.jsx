// 단골: 찜한 노포·다녀온 노포·도감 (기획서 MVP 저장, 후순위 도감). 1차 시연 프로토타입과 같다.
// 로그인한 사용자만 쓴다 (CLAUDE.md). 소셜 로그인이 붙기 전까지는 로그인 안내 화면만 보인다.
import { avatar } from '../lib/shared.js'

export default function BookPage({ needLogin }) {
  return (
    <div className="gate">
      <img src={avatar(false)} alt="" />
      <p className="sec" style={{ justifyContent: 'center', padding: 0 }}>
        달수의 단골 장부
      </p>
      <p>로그인하면 저장한 노포와 다녀온 노포를 모아 볼 수 있어유.</p>
      <button type="button" className="ghost" onClick={needLogin}>
        로그인하기
      </button>
    </div>
  )
}
