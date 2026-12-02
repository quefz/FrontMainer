import { defineConfig } from "vite";

export default defineConfig({
  // Собранный сайт кладём в backend/web: его раздаёт node.py, и папка хранится в git
  // (frontend/dist указан в .gitignore, поэтому раньше сайт пропадал после клонирования).
  build: {
    outDir: "../backend/web",
    emptyOutDir: true,
  },
  // В режиме разработки (npm run dev) запросы /api проксируются на полный узел (node.py, порт 8000)
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
