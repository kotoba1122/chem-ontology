import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { AntDesignVueResolver } from 'unplugin-vue-components/resolvers'
import path from 'path'

export default defineConfig({
  base: '/app/',
  plugins: [
    vue(),
    AutoImport({ resolvers: [AntDesignVueResolver()] }),
    Components({ resolvers: [AntDesignVueResolver({ importStyle: false })] }),
  ],
  resolve: { alias: { '@': path.resolve(__dirname, 'src') } },
  server: {
    proxy: { '/api': 'http://127.0.0.1:5000' },
  },
  build: { outDir: '../backend/static_vue', emptyOutDir: true },
})
