import type { Map as LibreMap } from 'maplibre-gl'
import type { Layer, Observation } from './useObservation'

const keys: Layer[] = ['rgb', 'ndwi', 'mask']

export function useObservationLayers(map: LibreMap, result: Ref<Observation | undefined>) {
  const layer = ref<Layer>('rgb')
  const opacity = ref(100)
  const visible = ref(true)
  const status = ref<'loading' | 'ready' | 'failed'>('loading')
  const motion = !matchMedia('(prefers-reduced-motion: reduce)').matches
  function paint() {
    if (status.value !== 'ready') return
    for (const key of keys) {
      const id = 'observation-' + key
      map.setPaintProperty(id, 'raster-opacity', visible.value && key === layer.value ? opacity.value / 100 : 0)
    }
  }
  watch([layer, opacity, visible], paint)
  watch(result, async (data, _, cleanup) => {
    status.value = 'loading'
    if (!data) return
    let disposed = false
    cleanup(() => {
      disposed = true
      for (const key of keys) {
        const id = 'observation-' + key
        if (map.getLayer(id)) map.removeLayer(id)
        if (map.getSource(id)) map.removeSource(id)
      }
    })
    layer.value = 'rgb'
    opacity.value = 100
    visible.value = true
    try {
      const images = keys.map(key => {
        const img = new Image()
        img.src = data.images[key]
        return img
      })
      const [{ previewGrid }] = await Promise.all([
        import('../utils/previewGrid'), Promise.all(images.map(img => img.decode())),
      ])
      if (disposed) return
      const { coordinates, width, height, lookup } = previewGrid(data)
      images.forEach((img, index) => {
        if (img.naturalWidth !== width || img.naturalHeight !== height) throw new Error('Preview size mismatch')
        const canvas = document.createElement('canvas')
        canvas.width = width
        canvas.height = height
        const ctx = canvas.getContext('2d')!
        ctx.drawImage(img, 0, 0)
        const source = new Uint32Array(ctx.getImageData(0, 0, width, height).data.buffer)
        const output = ctx.createImageData(width, height)
        const pixels = new Uint32Array(output.data.buffer)
        for (let i = 0; i < lookup.length; i++) pixels[i] = source[lookup[i]!]!
        ctx.putImageData(output, 0, 0)
        const id = 'observation-' + keys[index]
        map.addSource(id, { type: 'canvas', canvas, coordinates, animate: false })
        map.addLayer({ id, type: 'raster', source: id, paint: {
          'raster-opacity': 0, 'raster-fade-duration': 0,
          'raster-opacity-transition': { duration: motion ? 180 : 0, delay: 0 },
          'raster-resampling': keys[index] === 'rgb' ? 'linear' : 'nearest',
        } })
      })
      status.value = 'ready'
      paint()
    } catch {
      if (!disposed) status.value = 'failed'
    }
  })
  return { layer, visible, opacity, status }
}
