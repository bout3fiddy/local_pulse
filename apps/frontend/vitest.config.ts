import { defineConfig } from 'vitest/config';
import solidPlugin from 'vite-plugin-solid';
import { resolve } from 'path';

export default defineConfig({
  mode: 'development',
  plugins: [solidPlugin({ ssr: false })],

  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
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
    alias: {
      '@': resolve(__dirname, 'src'),
      '@components': resolve(__dirname, 'src/components'),
      '@pages': resolve(__dirname, 'src/pages'),
      '@stores': resolve(__dirname, 'src/stores'),
      '@lib': resolve(__dirname, 'src/lib'),
    },
  },
});
