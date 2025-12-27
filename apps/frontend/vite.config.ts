import { defineConfig } from 'vite';
import solidPlugin from 'vite-plugin-solid';
import { resolve } from 'path';

export default defineConfig({
  plugins: [solidPlugin()],
  
  root: '.',
  publicDir: false, // Don't copy public folder, Flask handles static files
  
  server: {
    port: 3000,
    // Proxy API requests to FastAPI backend
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/auth': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  
  build: {
    target: 'esnext',
    outDir: 'static/js/dist',
    emptyOutDir: true,
    manifest: true, // Generate manifest.json for Flask integration
    rollupOptions: {
      input: {
        // Main entry point for islands
        main: resolve(__dirname, 'src/main.tsx'),
      },
      output: {
        entryFileNames: '[name]-[hash].js',
        chunkFileNames: '[name]-[hash].js',
        assetFileNames: '[name]-[hash].[ext]',
      },
    },
  },
  
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src'),
      '@components': resolve(__dirname, 'src/components'),
      '@islands': resolve(__dirname, 'src/islands'),
      '@utils': resolve(__dirname, 'src/utils'),
    },
  },
});
