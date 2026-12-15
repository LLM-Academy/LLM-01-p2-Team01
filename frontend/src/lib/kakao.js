// 카카오 지도 SDK 불러오기. 키가 없거나(서버 KAKAO_JS_KEY) 도메인이 등록 안 돼 못 불러오면 null → 화면은 예전 지도(Leaflet)를 쓴다
let once = null
export function loadKakao() {
  once ||= fetch('/api/config')
    .then((r) => r.json())
    .then(({ kakao_js_key: key }) =>
      key
        ? new Promise((ok) => {
            const s = document.createElement('script')
            s.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${key}&libraries=clusterer&autoload=false`
            s.onload = () => (window.kakao?.maps ? window.kakao.maps.load(() => ok(window.kakao)) : ok(null))
            s.onerror = () => ok(null)
            document.head.appendChild(s)
          })
        : null,
    )
    .catch(() => null)
  return once
}

// GeoJSON 구 경계 → 선 여러 개 ([경도, 위도] 목록들)
export function rings(geometry) {
  return geometry.type === 'Polygon' ? geometry.coordinates : geometry.coordinates.flat(1)
}
