const core = 'https://earthwatch-core-900000380471.asia-south1.run.app'
const routes = ['investigations', 'observations', 'follow-ups', 'water-series', 'water-series/preview']

export default defineEventHandler(async (event) => {
  const path = getRouterParam(event, 'path')
  if (!path || !routes.includes(path)) throw createError({ statusCode: 404 })
  if (!getHeader(event, 'content-type')?.startsWith('application/json')) {
    throw createError({ statusCode: 415 })
  }

  const identity = await fetch(
    'http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity?audience=' + encodeURIComponent(core),
    { headers: { 'Metadata-Flavor': 'Google' } },
  )
  if (!identity.ok) throw createError({ statusCode: 502 })
  const response = await fetch(core + '/api/v1/' + path, {
    method: 'POST',
    redirect: 'error',
    headers: {
      Authorization: 'Bearer ' + await identity.text(),
      'Content-Type': 'application/json',
      Accept: getHeader(event, 'accept') || '*/*',
    },
    body: JSON.stringify(await readBody(event)),
  })
  setResponseStatus(event, response.status)
  setHeader(event, 'Cache-Control', 'no-store')
  setHeader(event, 'Content-Type', response.headers.get('content-type') || 'application/json')
  if (response.body) return sendStream(event, response.body)
})
