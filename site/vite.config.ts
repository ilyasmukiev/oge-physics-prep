import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  base: process.env.VITE_BASE || './',
  server: { port: 4321, host: '127.0.0.1' },
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
});
