import react from '@vitejs/plugin-react';
import { createReadStream, existsSync } from 'node:fs';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

const isolation = { 'Cross-Origin-Opener-Policy': 'same-origin', 'Cross-Origin-Embedder-Policy': 'credentialless' };
const api = process.env.MYTUTOR_API ?? 'http://127.0.0.1:8020';

// The dev server would rewrite these runtime files; the browser needs them untouched.
const serveOrt: Plugin = {
  name: 'serve-ort',
  configureServer(server) {
    server.middlewares.use((req, res, next) => {
      const path = (req.url ?? '').split('?')[0];
      const file = `public${path}`;
      if (!/^\/ort\/[\w.-]+$/.test(path) || !existsSync(file)) return next();
      res.setHeader('Content-Type', path.endsWith('.wasm') ? 'application/wasm' : 'text/javascript');
      res.setHeader('Cross-Origin-Embedder-Policy', 'credentialless');
      createReadStream(file).pipe(res);
    });
  },
};

export default defineConfig({
  plugins: [react(), serveOrt],
  worker: { format: 'es' },
  build: { target: 'es2022', chunkSizeWarningLimit: 3000 },
  optimizeDeps: { exclude: ['@huggingface/transformers', 'kokoro-js'] },
  server: { headers: isolation, proxy: { '/api': api, '/models': api } },
  test: {
    environment: 'jsdom', globals: true, setupFiles: 'tests/setup.ts', include: ['tests/**/*.test.{ts,tsx}'],
    coverage: {
      include: ['src/**'], exclude: ['src/main.tsx', 'src/**/*.worker.ts', 'src/**/*.css'],
      thresholds: { lines: 100, branches: 100, functions: 100, statements: 100 },
    },
  },
});
