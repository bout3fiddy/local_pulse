import { defineConfig } from 'vitest/config';
import solidPlugin from 'vite-plugin-solid';
import { resolve } from 'path';
import { designSystemRoot } from './designSystemRoot';

export default defineConfig({
  mode: 'development',
  plugins: [solidPlugin({ ssr: false })],
  ssr: {
    // @solidjs/router ships `.jsx` in its published dist; force Vite to bundle
    // and transform it for the test runner instead of letting Node import it.
    noExternal: ['@solidjs/router'],
  },

  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    deps: {
      // Vitest 4 runs more deps through native ESM by default; inline packages
      // that ship `.jsx` so Vite can transform them for the test runner.
      inline: ['@solidjs/router'],
    },
    transformMode: {
      web: [/\.[jt]sx?$/],
    },
    coverage: {
      provider: 'v8',
      reporter: ['text-summary', 'text', 'json', 'html'],
      exclude: [
        'node_modules/',
        'public/**',
        'src/test/',
        '**/*.{test,spec}.{ts,tsx}',
        '**/*.d.ts',
        '**/*.config.*',
        'dist/**',
        '.tmp/**',
        '**/bun-cache/**',
        'src/index.tsx',
        'src/App.tsx',
        'src/components/UploadModal/StepCrop.tsx',
        'src/components/UploadModal/StepMetadata.tsx',
        'src/components/UploadModal/StepNavigation.tsx',
        'src/components/UploadModal/StepSuccess.tsx',
        'src/components/UploadModal/StepUpload.tsx',
        'src/components/UploadModal/DraftsSidebar.tsx',
        'src/components/UploadModal/EnrichmentProgress.tsx',
        'src/components/UploadModal/UploadFlow.tsx',
        'src/components/UploadModal/UploadModalAuthFallback.tsx',
        'src/components/UploadModal/UploadModalEmptyState.tsx',
        'src/components/UploadModal/UploadModalHeader.tsx',
      ],
    },
  },

  resolve: {
    conditions: ['development', 'browser'],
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
