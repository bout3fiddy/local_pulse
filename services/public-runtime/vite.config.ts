import { defineConfig, type Plugin } from 'vite';
import solidPlugin from 'vite-plugin-solid';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';
import { readFileSync } from 'fs';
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

/**
 * Inline critical CSS and defer the full stylesheet to eliminate render-blocking.
 *
 * Reads src/styles/critical-inline.css at build time, resolves __FONT:Name__
 * placeholders against hashed font filenames in the bundle, and replaces the
 * blocking CSS <link> with:
 *   <style>{critical CSS}</style>
 *   <link … media="print" onload="this.media='all'">
 *   <noscript><link … ></noscript>
 */
function deferCssPlugin(): Plugin {
  return {
    name: 'defer-css',
    enforce: 'post',
    transformIndexHtml(html, ctx) {
      if (!ctx.bundle) return html;

      // Read and minify the critical CSS source
      const criticalPath = resolve(__dirname, 'src/styles/critical-inline.css');
      let css = readFileSync(criticalPath, 'utf-8')
        .replace(/\/\*[\s\S]*?\*\//g, '') // strip comments
        .replace(/\s+/g, ' ')            // collapse whitespace
        .replace(/\s*([{}:;,])\s*/g, '$1') // remove space around delimiters
        .trim();

      // Resolve __FONT:Name__ placeholders to hashed filenames from the bundle
      const fontKeys = Object.keys(ctx.bundle).filter((k) => k.endsWith('.woff2'));
      for (const key of fontKeys) {
        // key is e.g. "assets/GeistMono-Regular-BxSzyECb.woff2"
        const filename = key.split('/').pop()!;
        const stem = filename.replace(/-[\w]+\.woff2$/, ''); // "GeistMono-Regular"
        css = css.split(`__FONT:${stem}__`).join(`/${key}`);
      }

      // Replace the blocking CSS <link> with inline critical + deferred full CSS.
      // The media swap from "print" → "all" is done by src/index.tsx (CSP-safe).
      return html.replace(
        /<link\s+rel="stylesheet"[^>]*href="(\/assets\/main-[^"]+\.css)"[^>]*>/,
        (_match, href: string) =>
          `<style>${css}</style>\n` +
          `    <link rel="stylesheet" href="${href}" media="print" id="deferred-css">\n` +
          `    <noscript><link rel="stylesheet" href="${href}"></noscript>`,
      );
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
    deferCssPlugin(),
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
      {
        find: /^@localpulse\/cli\/(.*)$/,
        replacement: `${resolve(__dirname, '../../packages/lp-cli/src')}/$1`,
      },
    ],
  },
});
