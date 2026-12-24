export default defineEventHandler((event) => {
  const origin = useRuntimeConfig(event).public.siteUrl || getRequestURL(event).origin
  setHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  return `User-agent: *
Allow: /
Sitemap: ${new URL('/sitemap.xml', origin).href}
`
})
