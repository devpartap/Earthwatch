#version 300 es
precision highp float;
uniform sampler2D surfaceMap, cloudMap, nightMap;
uniform bool showCityLights;
uniform vec2 rotation;
uniform float size, radius;
uniform vec3 daylight;
out vec4 pixel;

void main() {
  // Orthographic projection. The front hemisphere faces positive Z.
  vec2 p = (gl_FragCoord.xy - size * .5) / radius;
  float r = length(p);
  float lit = max(0., -p.x);
  float halo = exp(-abs(r-1.)*24.)*.24 + exp(-abs(r-1.)*115.)*.18;
  // Fade the outer glow before it reaches the canvas boundary at maximum zoom.
  halo *= 1. - smoothstep(1., size * .5 / radius, r);
  // The silhouette is inside a full-screen triangle. Blend its coverage in screen pixels.
  float edge = .7 * fwidth(r);
  float coverage = 1. - smoothstep(1.-edge, 1.+edge, r);
  vec3 atmosphere = daylight * halo * lit;
  if (coverage == 0.) {
    pixel = vec4(atmosphere, 1.);
    return;
  }

  float z = sqrt(max(0.,1.-r*r));
  float c = cos(rotation.y), s = sin(rotation.y);
  vec2 uv = vec2(.5 + (atan(p.x, z*c-p.y*s)+rotation.x)/6.2831853,
                 .5 - asin(clamp(p.y*c+z*s,-1.,1.))/3.14159265);
  vec3 surface = texture(surfaceMap, uv).rgb;
  float clouds = texture(cloudMap, uv).r;
  vec3 albedo = mix(surface, vec3(1.), pow(clouds,.83));
  float lightAngle = -p.x+.19*z;
  float shade = smoothstep(-.12,.28,lightAngle);
  float diffuse = pow(max(0.,lightAngle),.54);
  float rim = pow(1.-z,3.)*.32 + pow(1.-z,12.)*.7;
  vec3 brightness = albedo*(.15+.80*diffuse)*shade + (rim+halo)*lit;
  if (showCityLights) {
    // Suppress the night map's blue background and fade city lights at dawn.
    float lights = max(texture(nightMap, uv).r - .065, 0.);
    float night = 1. - smoothstep(-.22, .06, lightAngle);
    brightness += vec3(1., .76, .44) * pow(lights, .68) * night * (1. - .65*clouds);
  }
  pixel = vec4(mix(atmosphere, min(daylight*brightness, vec3(1.)), coverage), 1.);
}
