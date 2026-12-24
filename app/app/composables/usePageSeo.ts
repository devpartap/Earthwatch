import { pages } from '#shared/pages'

export function usePageSeo(path: keyof typeof pages) {
  const { title, description } = pages[path]
  const origin = useRuntimeConfig().public.siteUrl || useRequestURL().origin
  const url = new URL(path, origin).href
  const image = new URL('/poster.webp', origin).href

  useHead({ link: [{ rel: 'canonical', href: url }] })
  useSeoMeta({
    title, description,
    ogSiteName: 'EarthWatch',
    ogType: path === '/' ? 'website' : 'article',
    ogTitle: title,
    ogDescription: description,
    ogUrl: url,
    ogImage: image,
    ogImageAlt: 'Sunlight over India and the Indian Ocean seen from space',
    twitterCard: 'summary',
    twitterTitle: title,
    twitterDescription: description,
    twitterImage: image,
  })
}
