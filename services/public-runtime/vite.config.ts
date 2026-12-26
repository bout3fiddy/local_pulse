import { defineConfig, type Plugin } from 'vite';
import solidPlugin from 'vite-plugin-solid';
import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'path';
import { readFileSync } from 'fs';

const PRELOADED_FONT_STEMS = new Set([
  'Anybody-ExtraBold',
  'Chivo-Regular',
  'Chivo-SemiBold',
]);

/** Extract the unhashed font stem from a Vite bundle asset (handles base64url hyphens in hashes). */
function extractFontStem(key: string, bundle: Record<string, unknown>): string {
  const entry = bundle[key] as { names?: string[]; name?: string } | undefined;
  const original = entry?.names?.[0] ?? entry?.name;
  if (original && original.endsWith('.woff2')) {
    return original.slice(0, -'.woff2'.length);
  }
  const filename = key.split('/').pop()!;
  return filename.replace(/-[A-Za-z0-9_-]{8}\.woff2$/, '');
}

/** Inject <link rel="preload"> for above-the-fold .woff2 font assets discovered at build time. */
function fontPreloadPlugin(): Plugin {
  return {
    name: 'font-preload',
    enforce: 'post',
    transformIndexHtml(_html, ctx) {
      if (!ctx.bundle) return [];
      const bundle = ctx.bundle;
      return Object.keys(bundle)
        .filter((k) => k.endsWith('.woff2') && PRELOADED_FONT_STEMS.has(extractFontStem(k, bundle)))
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
 * Reads src/design-system/tokens/critical.css at build time, resolves __FONT:Name__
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
      const criticalPath = resolve(__dirname, 'src/design-system/tokens/critical.css');
      let css = readFileSync(criticalPath, 'utf-8')
        .replace(/\/\*[\s\S]*?\*\//g, '') // strip comments
        .replace(/\s+/g, ' ')            // collapse whitespace
        .replace(/\s*([{}:;,])\s*/g, '$1') // remove space around delimiters
        .trim();

      // Resolve __FONT:Name__ placeholders to hashed filenames from the bundle
      const fontKeys = Object.keys(ctx.bundle).filter((k) => k.endsWith('.woff2'));
      for (const key of fontKeys) {
        const stem = extractFontStem(key, ctx.bundle);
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

// Sentry browser DSN is public by design (per Sentry docs). Embedding it at
// build time mirrors the existing __LP_BUILD_ID__ pattern; the same env var
// (`SENTRY_DSN`) powers both backend (runtime) and frontend (build time).
const FRONTEND_SENTRY_DSN = process.env.SENTRY_DSN ?? '';
const FRONTEND_SENTRY_ENVIRONMENT = process.env.ENVIRONMENT ?? 'development';

export default defineConfig({
  define: {
    __LP_BUILD_ID__: JSON.stringify(FRONTEND_BUILD_ID),
    __LP_SENTRY_DSN__: JSON.stringify(FRONTEND_SENTRY_DSN),
    __LP_SENTRY_ENVIRONMENT__: JSON.stringify(FRONTEND_SENTRY_ENVIRONMENT),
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
      allow: [resolve(__dirname, '../..')],
    },
    // Proxy API + MCP requests to the TS backend (single service on :8080)
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/mcp': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:8080',
        changeOrigin: true,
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
        find: /^@localpulse\/cli\/(.*)$/,
        replacement: `${resolve(__dirname, '../../packages/lp-cli/src')}/$1`,
      },
    ],
  },
});
