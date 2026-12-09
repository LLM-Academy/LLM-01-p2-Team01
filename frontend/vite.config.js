import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // npm run dev 때 /api 요청을 로컬 백엔드(docker compose의 app)로 넘긴다
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
