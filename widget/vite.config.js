import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [preact()],
  build: {
    lib: {
      entry: 'src/widget.jsx',
      name: 'LeadFlowWidget',
      formats: ['iife'],
      fileName: () => 'leadflow-widget.js',
    },
    cssCodeSplit: false,
  },
});
