import { resolve } from 'node:path';
import { defineConfig } from 'vite';
import solid from 'vite-plugin-solid';

export default defineConfig({
  root: resolve(__dirname, 'ui'),
  plugins: [solid()],
  base: './',
  build: {
    outDir: resolve(__dirname, 'dist/ui'),
    emptyOutDir: true,
    rollupOptions: {
      input: {
        options: resolve(__dirname, 'ui/options.html'),
      },
    },
  },
});
