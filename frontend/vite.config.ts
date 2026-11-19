import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// 开发与预览代理。默认仍是本机 8000，可用 VITE_DEV_API_PROXY 指向其他后端。
const devApiProxy = process.env.VITE_DEV_API_PROXY ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 3000,
    proxy: {
      "/api": {
        target: devApiProxy,
        changeOrigin: true,
      },
    },
  },
  test: {
    // 目前只测纯逻辑（工具函数、store、轮询），无需 DOM 环境
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
  preview: {
    proxy: {
      "/api": {
        target: devApiProxy,
        changeOrigin: true,
      },
    },
  },
});
