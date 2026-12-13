#version 300 es
precision highp float;

in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uBgTex;
uniform sampler2D uShipTex;
uniform int uHasBgTex;
uniform vec3 uNeutralColor;
uniform int uPremultBlend;
uniform int uShipOnly;
uniform vec2 uViewportSize;

void main() {
  ivec2 px = ivec2(gl_FragCoord.xy);
  vec4 ship = texelFetch(uShipTex, px, 0);

  if (uShipOnly == 1) {
    fragColor = ship;
    return;
  }

  vec3 bg;
  if (uHasBgTex == 1) {
    vec2 uv = (vec2(px) + 0.5) / uViewportSize;
    // WebGL gl_FragCoord.y = 0 is bottom of canvas; with UNPACK_FLIP_Y_WEBGL = false,
    // image top is v = 0, so sample at (uv.x, 1.0 - uv.y) for exact top-down alignment.
    bg = texture(uBgTex, vec2(uv.x, 1.0 - uv.y)).rgb;
  } else {
    bg = uNeutralColor;
  }

  // Strict zero-diff outside ship mask
  if (ship.a <= 0.0) {
    fragColor = vec4(bg, 1.0);
    return;
  }

  vec3 outRgb;
  if (uPremultBlend == 1) {
    outRgb = ship.rgb + bg * (1.0 - ship.a);
  } else {
    outRgb = mix(bg, ship.rgb, ship.a);
  }

  fragColor = vec4(clamp(outRgb, 0.0, 1.0), 1.0);
}
