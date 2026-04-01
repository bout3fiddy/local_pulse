import { defineConfig, type Plugin } from 'vite';
import solidPlugin from 'vite-plugin-solid';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';
import { designSystemRoot } from './designSystemRoot';

/** Inject <link rel="preload"> for .woff2 font assets discovered at build time. */
function fontPreloadPlugin(): Plugin {
  return {
    name: 'font-preload',
    enforce: 'post',
    transformIndexHtml(_html, ctx) {
      if (!ctx.bundle) return [];
      return Object.keys(ctx.bundle)
        .filter((k) => k.endsWith('.woff2'))
        .map((f) => ({
          tag: 'link',
          attrs: { rel: 'preload', as: 'font', type: 'font/woff2', href: `/${f}`, crossorigin: 'anonymous' },
          injectTo: 'head' as const,
        }));
    },
  };
}

export const FRONTEND_BUILD_TARGET = 'es2022';
const FRONTEND_BUILD_ID =
  process.env.FRONTEND_BUILD_ID ??
  process.env.RAILWAY_DEPLOYMENT_ID ??
  process.env.GITHUB_SHA ??
  new Date().toISOString();

export default defineConfig({
  define: {
    __LP_BUILD_ID__: JSON.stringify(FRONTEND_BUILD_ID),
  },
  plugins: [
    solidPlugin(),
    tailwindcss(),
    fontPreloadPlugin(),
  ],

  root: '.',

  server: {
    port: 3000,
    allowedHosts: ['host.docker.internal'],
    fs: {
      allow: [resolve(__dirname, '../..'), designSystemRoot],
    },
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
    target: FRONTEND_BUILD_TARGET,
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
      },
      output: {
        manualChunks: {
          'solid-vendor': ['solid-js', 'solid-js/web', 'solid-js/store'],
          'router': ['@solidjs/router'],
        },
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
