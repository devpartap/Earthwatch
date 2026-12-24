import tailwindcss from '@tailwindcss/vite'

export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  runtimeConfig: { public: { siteUrl: '', apiBase: 'http://127.0.0.1:8000' } },
  css: ['~/assets/css/main.css'],
  vite: { plugins: [tailwindcss()] },
  app: {
    head: {
      htmlAttrs: { lang: 'en', 'data-theme': 'space' },
      link: [{ rel: 'icon', href: '/favicon.ico?v=earth' }],
    },
  },
})
