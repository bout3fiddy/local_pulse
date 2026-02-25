import { defineConfig } from 'vite';
import solidPlugin from 'vite-plugin-solid';
import tailwindcss from '@tailwindcss/vite';
import { existsSync } from 'fs';
import { resolve } from 'path';

export const LEGACY_BUILD_TARGET = 'es2018';

const DESIGN_SYSTEM_CANDIDATES = [
  resolve(__dirname, '../../libs/web/design-system'),
  resolve(__dirname, '../design-system'),
];

const designSystemRoot =
  DESIGN_SYSTEM_CANDIDATES.find((candidate) => existsSync(resolve(candidate, 'components'))) ??
  DESIGN_SYSTEM_CANDIDATES[DESIGN_SYSTEM_CANDIDATES.length - 1];

export default defineConfig({
  plugins: [
    solidPlugin(),
    tailwindcss(),
  ],

  root: '.',

  server: {
    port: 3000,
    allowedHosts: ['host.docker.internal'],
    // Proxy API requests to FastAPI backend
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/ingestion': {
        target: 'http://localhost:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/ingestion/, ''),
      },
    },
  },

  build: {
    target: LEGACY_BUILD_TARGET,
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
      },
    },
  },

  resolve: {
    alias: [
      { find: /^@\//, replacement: `${resolve(__dirname, 'src')}/` },
      {
        find: /^@design-system\/(.*)$/,
        replacement: `${designSystemRoot}/$1`,
      },
    ],
  },
});
