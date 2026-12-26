import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

// 前端单元测试配置（Vitest 4 + Vite 8 复用同一套别名/插件）
// - 默认运行环境为 node：service / domain / store 等纯逻辑测试无需 DOM
// - 组件测试如需 DOM，可在文件顶部加注释：// @vitest-environment jsdom
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    environment: 'node',
    globals: false,
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    // 与 vite build 的 tsc 校验解耦：仅执行 .test/.spec 文件
    exclude: ['node_modules', 'dist', '**/e2e/**'],
  },
});
