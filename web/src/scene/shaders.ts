export const dotVertex = /* glsl */ `
  attribute vec3 aSeason;
  attribute vec3 aWeeks;
  attribute float aMiss;    // size of the miss, 1.0 is this grid's usual miss
  attribute float aRidge;
  attribute float aDay;     // 0..1 through the season
  attribute float aGrid;    // which grid, counted from 0
  attribute float aHue;     // 0 in the west, 1 in the east
  attribute float aSeed;

  uniform vec3 uForm;       // weights of brain, season, weeks
  uniform float uTime, uUntil, uSize, uFocus, uColours, uFrozen, uShow;

  varying vec3 vColour;
  varying float vAlpha;

  vec3 spectrum(float t) {
    // A walk through the map: western blue, central violet and rose, eastern gold.
    vec3 a = vec3(0.16, 0.42, 1.0), b = vec3(0.55, 0.32, 1.0);
    vec3 c = vec3(1.0, 0.36, 0.55), d = vec3(1.0, 0.72, 0.3);
    return t < 0.34 ? mix(a, b, t / 0.34) : t < 0.67 ? mix(b, c, (t - 0.34) / 0.33)
                                                     : mix(c, d, (t - 0.67) / 0.33);
  }

  void main() {
    vec3 p = position * uForm.x + aSeason * uForm.y + aWeeks * uForm.z;

    // While changing shape the dots swirl instead of sliding in straight lines.
    float moving = 1.0 - max(uForm.x, max(uForm.y, uForm.z));
    vec3 whirl = vec3(sin(p.y * 3.0 + aSeed * 6.3), cos(p.z * 3.0 + aSeed * 5.1), sin(p.x * 3.0 + aSeed * 7.7));
    p += whirl * moving * 0.7;

    // The Mind drifts a little, as if thinking. The Twin does not.
    float alive = 1.0 - uFrozen;
    p += normalize(p + 0.001) * sin(uTime * 0.9 + aSeed * 6.28) * 0.006 * alive;

    vec4 view = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * view;

    // The far half of the brain falls into shadow, so the near folds stay readable.
    vec3 centre = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    float facing = dot(normalize(p * vec3(0.55, 0.8, 1.6)), normalize(cameraPosition - centre));
    float near = mix(1.0, mix(0.07, 1.0, smoothstep(-0.25, 0.4, facing)), uForm.x);

    float good = exp(-aMiss * 0.6);
    float awful = smoothstep(4.0, 7.0, aMiss);
    float fresh = exp(-pow((uUntil - aDay) * 26.0, 2.0)) * step(uUntil, 0.999);
    float twinkle = 0.86 + 0.14 * sin(uTime * (1.0 + aSeed * 2.0) + aSeed * 40.0) * alive;

    vec3 deep = mix(vec3(0.0, 0.05, 0.58), vec3(0.12, 0.20, 0.32), uFrozen);
    vec3 bright = mix(vec3(0.36, 0.60, 1.0), vec3(0.72, 0.86, 1.0), uFrozen);
    float fold = mix(1.0, aRidge, uForm.x);
    float lit = good * fold * fold;
    vec3 blue = mix(deep, bright, smoothstep(0.0, 0.85, lit));
    blue = mix(blue, vec3(0.92, 0.96, 1.0), smoothstep(0.72, 1.0, lit) * 0.75);
    vec3 region = spectrum(aHue) * (0.35 + 0.9 * good * fold);
    vColour = mix(blue, region, uColours);
    vColour = mix(vColour, vec3(1.0, 0.42, 0.16), awful * (1.0 - 0.6 * uFrozen));
    vColour += vec3(0.7, 0.85, 1.0) * fresh;

    float focused = uFocus < 0.0 ? 1.0 : (abs(aGrid - uFocus) < 0.5 ? 2.4 : 0.22);
    float born = step(aDay, uUntil);
    vAlpha = (0.1 + 0.55 * lit + 0.55 * awful) * twinkle * focused * born * near * uShow;

    float size = uSize * (0.7 + 0.75 * good * fold + 1.7 * awful + 1.2 * fresh) * (0.75 + aSeed * 0.5);
    gl_PointSize = vAlpha < 0.004 ? 0.0 : clamp(size / -view.z, 1.0, 26.0);
  }
`;

export const dotFragment = /* glsl */ `
  varying vec3 vColour;
  varying float vAlpha;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float glow = exp(-d * d * 4.5) - 0.011;
    if (glow <= 0.0) discard;
    gl_FragColor = vec4(vColour * glow * vAlpha, 1.0);
  }
`;

export const strandVertex = /* glsl */ `
  varying float vAlong;
  void main() {
    vAlong = uv.x;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

export const strandFragment = /* glsl */ `
  uniform float uTime, uShow, uStrong;
  varying float vAlong;
  void main() {
    float pulse = exp(-pow(fract(vAlong - uTime * 0.22) - 0.5, 2.0) * 90.0);
    float ends = smoothstep(0.0, 0.06, vAlong) * smoothstep(1.0, 0.94, vAlong);
    vec3 colour = mix(vec3(0.35, 0.55, 1.0), vec3(1.0), pulse);
    gl_FragColor = vec4(colour * (0.16 + 0.5 * uStrong + pulse * (0.8 + uStrong)) * ends * uShow, 1.0);
  }
`;

export const fogFragment = /* glsl */ `
  uniform float uTime;
  uniform float uAspect;
  varying vec2 vUv;
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y);
  }
  float cloud(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 5; i++) { v += a * noise(p); p = p * 2.03 + 17.0; a *= 0.5; }
    return v;
  }
  void main() {
    vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
    float c = cloud(p * 2.2 + vec2(uTime * 0.012, 0.0) + cloud(p * 1.6 - uTime * 0.008));
    float ring = smoothstep(1.05, 0.15, length(p));
    vec3 colour = vec3(0.012, 0.035, 0.14) * smoothstep(0.42, 0.85, c) * 1.9 * ring;
    colour += vec3(0.0, 0.004, 0.022) + (hash(gl_FragCoord.xy) - 0.5) / 255.0;
    gl_FragColor = vec4(colour, 1.0);
  }
`;
