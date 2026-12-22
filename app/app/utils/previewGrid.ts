import type { CanvasSourceSpecification } from 'maplibre-gl'
import proj4 from 'proj4'
import type { Observation } from '../composables/useObservation'

// Inverse-map a Web Mercator canvas clipped to the API bbox into the sampled
// UTM grid. Share the lookup across the three PNGs. No measurement uses it.
export function previewGrid({ bbox, grid, preview_stride: stride }: Pick<Observation, 'bbox' | 'grid' | 'preview_stride'>) {
  const [west, south, east, north] = bbox
  const [a, b, left, d, e, top] = grid.transform
  const [rows, cols] = grid.shape
  const width = Math.ceil(cols / stride)
  const height = Math.ceil(rows / stride)
  const zone = grid.epsg - 32600
  if (zone < 1 || zone > 60 || b || d || a <= 0 || e >= 0 || !(width > 0 && height > 0 && width <= 1024 && height <= 1024))
    throw new Error('Unsupported observation grid')
  const project = proj4('EPSG:3857', `+proj=utm +zone=${zone} +datum=WGS84 +units=m`)
  const [x0, y0] = proj4('EPSG:3857', [west, north] as [number, number])
  const [x1, y1] = proj4('EPSG:3857', [east, south] as [number, number])
  const lookup = new Uint32Array(width * height)
  // Interpolate between projected control points every 32 preview pixels.
  function line(y: number) {
    const points: [number, number][] = []
    for (let i = 0; i < width + 32; i += 32) {
      const x = Math.min(width, i)
      const [u, v] = project.forward([x0 + (x1 - x0) * x / width, y0 + (y1 - y0) * y / height] as [number, number])
      // Python takes [::stride, ::stride], starting at full-resolution pixel centre (0.5, 0.5).
      points.push([((u - left) / a - .5) / stride, ((v - top) / e - .5) / stride])
    }
    return points
  }
  let upper = line(0)
  for (let y = 0; y < height; y += 32) {
    const end = Math.min(height, y + 32)
    const lower = line(end)
    for (let j = y; j < end; j++) {
      const t = (j + .5 - y) / (end - y)
      let x = 0
      let col = 0
      let row = 0
      for (let k = 0; k < upper.length; k++) {
        const nextCol = upper[k]![0] * (1 - t) + lower[k]![0] * t
        const nextRow = upper[k]![1] * (1 - t) + lower[k]![1] * t
        const stop = Math.min(width, k * 32)
        for (let i = x; i < stop; i++) {
          const f = (i + .5 - x) / (stop - x)
          const c = Math.max(0, Math.min(width - 1, Math.round(col + f * (nextCol - col))))
          const r = Math.max(0, Math.min(height - 1, Math.round(row + f * (nextRow - row))))
          lookup[j * width + i] = r * width + c
        }
        x = stop
        col = nextCol
        row = nextRow
      }
    }
    upper = lower
  }
  const coordinates: CanvasSourceSpecification['coordinates'] = [[west, north], [east, north], [east, south], [west, south]]
  return { width, height, lookup, coordinates }
}
