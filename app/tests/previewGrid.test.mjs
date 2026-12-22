import { test } from 'node:test'
import assert from 'node:assert/strict'
import { previewGrid } from '../app/utils/previewGrid.ts'

const dal = {
  bbox: [74.80859672906185, 34.05214415037633, 74.91696327093815, 34.14229584962367],
  grid: { epsg: 32643, transform: [10, 0, 482320, 0, -10, 3777960], shape: [1002, 1004] },
}

// Reference pixel centres projected independently with rasterio.warp.transform.
for (const [stride, points] of [
  [1, [[0,0,3,1], [1003,0,1001,2], [0,1001,2,1000], [1003,1001,1001,1001], [251,334,253,335]]],
  [3, [[0,0,1,1], [334,0,333,1], [0,333,1,333], [334,333,333,333], [83,111,84,111]]],
]) {
  test(`Dal Lake Web Mercator to UTM preview at stride ${stride}`, () => {
    const { width, height, lookup } = previewGrid({ ...dal, preview_stride: stride })
    assert.equal(width, Math.ceil(1004 / stride))
    assert.equal(height, Math.ceil(1002 / stride))
    for (const [x,y,col,row] of points)
      assert.equal(lookup[y * width + x], row * width + col)
  })
}
