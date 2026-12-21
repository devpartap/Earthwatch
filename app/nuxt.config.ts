import tailwindcss from '@tailwindcss/vite'

export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  runtimeConfig: { public: { apiBase: 'http://127.0.0.1:8000' } },
  css: ['~/assets/css/main.css'],
  vite: { plugins: [tailwindcss()] },
  app: {
    head: {
      title: 'EarthWatch — Explore Earth by satellite',
      htmlAttrs: { lang: 'en', 'data-theme': 'space' },
      meta: [{ name: 'description', content: 'Explore changes on Earth through satellite imagery.' }],
    },
  },
})
