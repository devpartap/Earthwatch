import { test } from 'node:test'
import assert from 'node:assert/strict'
import { resizeSquare, squareAt } from '../app/utils/square.ts'

// Independent series approximations of WGS84 metres per degree.
function checkSquare({ latitude, side_meters, bounds }) {
  const { north, south, west, east } = bounds
  const cos = n => Math.cos(n * latitude * Math.PI / 180)
  const height = (north - south) * (111132.92 - 559.82 * cos(2) + 1.175 * cos(4) - 0.0023 * cos(6))
  const width = (east - west) * (111412.84 * cos(1) - 93.5 * cos(3) + 0.118 * cos(5))
  assert.ok(Math.abs(height - side_meters) < 0.1)
  assert.ok(Math.abs(width - side_meters) < 0.1)
}

test('moving a 100 km square changes longitude span with latitude', () => {
  const spans = [0, 12, 34, 60].map(latitude => {
    const square = squareAt(latitude, 74, 100000)
    checkSquare(square)
    return square.bounds.east - square.bounds.west
  })
  assert.ok(spans[3] > spans[0] * 1.99)
})

test('resizing any corner keeps the opposite corner fixed and preserves the suggestion', () => {
  const original = squareAt(34, 74, 60000)
  for (const corner of ['nw', 'ne', 'sw', 'se']) {
    for (const side of [500, 50000, 75000, 100000]) {
      const edited = resizeSquare(original, corner, side)
      assert.equal(edited.side_meters, side)
      checkSquare(edited)
      for (const edge of [corner.includes('n') ? 'south' : 'north', corner.includes('e') ? 'west' : 'east'])
        assert.ok(Math.abs(edited.bounds[edge] - original.bounds[edge]) < 1e-9)
    }
  }
  assert.deepEqual(original, squareAt(34, 74, 60000))
})
