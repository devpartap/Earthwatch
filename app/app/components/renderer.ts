import fragment from './earth.frag?raw'

const vertex = `#version 300 es
void main() {
  vec2 corner = vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.);
  gl_Position = vec4(corner, 0., 1.);
}`

export async function createRenderer(canvas: HTMLCanvasElement) {
  const images = await Promise.all(['/earth.jpg', '/clouds.webp'].map(async src => {
    const image = new Image()
    image.src = src
    await image.decode()
    return image
  }))
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: false })
  if (!gl) throw new Error('WebGL unavailable')
  const program = gl.createProgram()!
  for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
    const shader = gl.createShader(type)!
    gl.shaderSource(shader, source)
    gl.compileShader(shader)
    gl.attachShader(program, shader)
    gl.deleteShader(shader)
  }
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program)!)
  gl.useProgram(program)
  const uniform = (name: string) => gl.getUniformLocation(program, name)
  images.forEach((image, i) => {
    gl.activeTexture(gl.TEXTURE0 + i)
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture())
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE)
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR)
    gl.generateMipmap(gl.TEXTURE_2D)
    gl.uniform1i(uniform(i ? 'cloudMap' : 'surfaceMap'), i)
  })
  const rgb = getComputedStyle(canvas).color.match(/\d+/g)!.map(n => Number(n)/255)
  gl.uniform3fv(uniform('daylight'), rgb.slice(0,3))
  const size = uniform('size'), radius = uniform('radius')
  const rotation = uniform('rotation'), light = uniform('light')
  return (longitude: number, latitude: number, zoom: number, angle: number) => {
    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.uniform1f(size, canvas.width)
    gl.uniform1f(radius, canvas.width * .38 * zoom)
    gl.uniform2f(rotation, longitude, latitude)
    gl.uniform2f(light, Math.cos(angle), Math.sin(angle))
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}
