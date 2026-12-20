import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8420" } },
  // os dicionários de inglês e espanhol vão no pacote; o app roda local, sem download pela rede
  build: { chunkSizeWarningLimit: 800 },
});
