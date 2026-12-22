import type { Region } from '../composables/usePreflight'

export type Square = Pick<Region, 'latitude' | 'longitude' | 'side_meters' | 'bounds'>

// Match the backend's local WGS84 scale at the edited centre.
function halfExtents(latitude: number, side: number) {
  const phi = latitude * Math.PI / 180
  const eccentricitySquared = 0.00669438
  const factor = 1 - eccentricitySquared * Math.sin(phi) ** 2
  const metresPerDegree = 6378137 * Math.PI / 180
  return {
    dx: side * Math.sqrt(factor) / (2 * metresPerDegree * Math.cos(phi)),
    dy: side * factor ** 1.5 / (2 * metresPerDegree * (1 - eccentricitySquared)),
  }
}

export function squareAt(latitude: number, longitude: number, side_meters: number): Square {
  const { dx, dy } = halfExtents(latitude, side_meters)
  return {
    latitude, longitude, side_meters,
    bounds: { west: longitude - dx, east: longitude + dx, south: latitude - dy, north: latitude + dy },
  }
}

export function resizeSquare(original: Square, corner: string, side: number) {
  const { north, south, west, east } = original.bounds
  const fromSouth = corner.includes('n')
  const fromWest = corner.includes('e')
  // Refine the new centre latitude while keeping the opposite corner fixed.
  let latitude = original.latitude
  for (let i = 0; i < 3; i++) {
    const { dy } = halfExtents(latitude, side)
    latitude = fromSouth ? south + dy : north - dy
  }
  const { dx } = halfExtents(latitude, side)
  return squareAt(latitude, fromWest ? west + dx : east - dx, side)
}
