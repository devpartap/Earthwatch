import { pages } from '#shared/pages'

export default defineEventHandler((event) => {
  const origin = new URL(useRuntimeConfig(event).public.siteUrl || getRequestURL(event).origin).origin
  const urls = Object.keys(pages).map(path => `  <url><loc>${origin}${path}</loc></url>`)
  setHeader(event, 'Content-Type', 'application/xml; charset=utf-8')
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls.join('\n')}
</urlset>`
})
