import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

// 集团业务诊断系统 - Vite 配置
// 后端 API 已就绪：http://localhost:8080/api/v1/{auth,projects,metrics,rules,...}
// 前端 dev/preview 端口：8000（可局域网访问，已绑定 0.0.0.0）
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '0.0.0.0',  // 绑定全部网卡，支持局域网访问
    port: 8000,
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
        // 启用 WebSocket 代理，用于 SSE 流式诊断接口
        ws: true,
      },
    },
  },
  preview: {
    host: '0.0.0.0',
    port: 8000,
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
        ws: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        // Vite 8 / Rollup 5 要求 manualChunks 为函数形式
        manualChunks(id) {
          if (id.includes('node_modules')) {
            if (id.includes('react-router') || /[\\/]react[\\/]|react-dom/.test(id)) {
              return 'react-vendor';
            }
            if (id.includes('recharts') || id.includes('framer-motion')) {
              return 'charts-vendor';
            }
          }
          return undefined;
        },
      },
    },
  },
}));
