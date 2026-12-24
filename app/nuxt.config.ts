import tailwindcss from '@tailwindcss/vite'

const firebase = process.env.NITRO_PRESET === 'firebase'
const site = 'https://earthwatch.site'

export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  devtools: { enabled: false },
  experimental: { externalVue: !firebase },
  nitro: {
    prerender: { routes: firebase ? ['/robots.txt'] : [] },
    firebase: {
      gen: 2,
      nodeVersion: '22',
      httpsOptions: {
        region: 'asia-south1',
        serviceAccount: 'earthwatch-web@earthwatch-61f71.iam.gserviceaccount.com',
        maxInstances: 2,
        timeoutSeconds: 900,
        cors: [site, 'https://earthwatch-61f71.web.app', 'https://earthwatch-61f71.firebaseapp.com'],
      },
    },
  },
  runtimeConfig: {
    public: {
      siteUrl: firebase ? site : '',
      // Stream long investigations directly through the function, bypassing Hosting's timeout.
      apiBase: firebase ? 'https://asia-south1-earthwatch-61f71.cloudfunctions.net/server' : 'http://127.0.0.1:8000',
    },
  },
  css: ['~/assets/css/main.css'],
  vite: { plugins: [tailwindcss()] },
  app: {
    head: {
      htmlAttrs: { lang: 'en', 'data-theme': 'space' },
      link: [{ rel: 'icon', href: '/favicon.ico?v=earth' }],
    },
  },
})
