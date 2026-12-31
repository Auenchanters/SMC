// GLSL for the worn metal, rubber, mud, soil and dust. It is added to three.js's own
// physically based material, so light, shadows and reflections still work as normal.
import { D } from "./model.mjs";

const NOISE = /* glsl */ `
uniform highp sampler3D uNoise; // ready-made cloud noise: one look-up instead of hundreds of sums
vec2 cloud(vec3 p) { // smooth between the stored points, or the bumps would show a grid
  vec3 s = p * 4.0 + 0.5, i = floor(s), f = s - i;
  f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return texture(uNoise, (i + f - 0.5) / 64.0).rg;
}
float fbm(vec3 p) { return 0.8 * cloud(p).r + 0.2 * cloud(p.zxy * 3.3 + 5.7).r; }
float vnoise(vec3 p) { return cloud(p).g; }
vec3 bump(vec3 n, vec3 view, float h) { // tilt the normal by the slope of a height, in screen space
  vec3 sx = dFdx(view), sy = dFdy(view);
  vec3 r1 = cross(sy, n), r2 = cross(n, sx);
  float det = dot(sx, r1);
  vec3 g = sign(det) * (dFdx(h) * r1 + dFdy(h) * r2);
  return normalize(abs(det) * n - g);
}`;

/** Tiling 3D noise. Red: four octaves together. Green: one octave. */
function makeNoise(THREE) {
  const n = 64, cells = 16;
  let seed = 1;
  const random = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
  const octaves = [16, 32, 64].map((c) => Float32Array.from({ length: c ** 3 }, random));
  const smooth = (t) => t * t * t * (t * (t * 6 - 15) + 10);
  const sample = (grid, c, x, y, z) => {
    const [i, j, k] = [x, y, z].map(Math.floor);
    const [u, v, w] = [smooth(x - i), smooth(y - j), smooth(z - k)];
    const g = (a, b, d) => grid[((k + d) % c) * c * c + ((j + b) % c) * c + ((i + a) % c)];
    const mix = (p, q, t) => p + (q - p) * t;
    return mix(mix(mix(g(0, 0, 0), g(1, 0, 0), u), mix(g(0, 1, 0), g(1, 1, 0), u), v), mix(mix(g(0, 0, 1), g(1, 0, 1), u), mix(g(0, 1, 1), g(1, 1, 1), u), v), w);
  };
  const data = new Uint16Array(n ** 3 * 2);
  const half = THREE.DataUtils.toHalfFloat;
  for (let z = 0, at = 0; z < n; z++) for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const one = sample(octaves[0], cells, (x / n) * cells, (y / n) * cells, (z / n) * cells);
    const two = sample(octaves[1], 32, (x / n) * 32, (y / n) * 32, (z / n) * 32);
    const three = octaves[2][z * n * n + y * n + x];
    data[at++] = half(0.5 * one + 0.25 * two + 0.19 * three);
    data[at++] = half(one);
  }
  const t = new THREE.Data3DTexture(data, n, n, n);
  t.format = THREE.RGFormat;
  t.type = THREE.HalfFloatType;
  t.wrapS = t.wrapT = t.wrapR = THREE.RepeatWrapping;
  t.minFilter = t.magFilter = THREE.LinearFilter;
  t.unpackAlignment = 1;
  t.needsUpdate = true;
  return t;
}
let noiseMap;
const noise = (THREE) => ({ value: (noiseMap ??= makeNoise(THREE)) });

// wear: paint lost at edges; rust; mud: how much sticks; grain: roughness of the surface
const FINISH = {
  paint: { wear: 1, rust: 1, mud: 1, grain: 0.25, rough: 0.5 },
  dark: { wear: 0.8, rust: 0.9, mud: 1, grain: 0.35, rough: 0.58 },
  steel: { wear: 0, rust: 0.75, mud: 1, grain: 0.3, rough: 0.42 },
  alu: { wear: 0, rust: 0, mud: 0.8, grain: 0.2, rough: 0.38 },
  rubber: { wear: 0, rust: 0, mud: 1.5, grain: 0.5, rough: 0.92 },
  tread: { wear: 0, rust: 0, mud: 1.15, grain: 0.6, rough: 0.92 },
  battery: { wear: 0, rust: 0, mud: 0.2, grain: 0.1, rough: 0.5 },
};
export const lift = { value: 0 }; // how far the whole rover is raised, so its mud goes with it
const DEFAULT = { wear: 0, rust: 0, mud: 0.6, grain: 0.15, rough: 0.6 };

export function ruggedMaterial(THREE, name, colour, metal) {
  if (name === "clear") return new THREE.MeshPhysicalMaterial({ name, color: colour, transparent: true, opacity: 0.16, roughness: 0.12, depthWrite: false, side: THREE.DoubleSide });
  const f = FINISH[name] ?? DEFAULT;
  const spinning = name === "rubber" || name === "tread";
  const m = new THREE.MeshPhysicalMaterial({
    name, color: colour, metalness: metal, roughness: f.rough,
    clearcoat: name === "paint" ? 0.25 : 0, clearcoatRoughness: 0.45,
  });
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uNoise = noise(THREE);
    shader.uniforms.uLift = lift;
    shader.uniforms.uFinish = { value: new THREE.Vector4(f.wear, f.rust, f.mud, f.grain) };
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>
        attribute float rim; varying float vRim; varying vec3 vPart; varying vec3 vWorld; varying vec3 vUp;`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        vRim = rim; vPart = position; vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
        vUp = normalize(mat3(modelMatrix) * normal);`);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>
        varying float vRim; varying vec3 vPart; varying vec3 vWorld; varying vec3 vUp;
        uniform vec4 uFinish; uniform float uLift; float gMud, gChip, gRust, gHeight; ${NOISE}`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        float broad = fbm(vPart * 0.034), fine = fbm(vPart * 0.22);
        float scratch = smoothstep(0.80, 0.86, vnoise(vec3(vPart.x * 0.03, vPart.yz * 0.9))) * smoothstep(0.45, 0.6, broad);
        // Paint chips off edges first, then in patches
        float worn = vRim * 0.42 + fine * 0.62 + broad * 0.30;
        gChip = uFinish.x * max(smoothstep(0.80, 0.85, worn), 0.7 * scratch);
        float primer = uFinish.x * smoothstep(0.765, 0.80, worn) * (1.0 - gChip);
        gRust = uFinish.y * smoothstep(0.50, 0.66, fbm(vPart * 0.05 + 9.0)) * (uFinish.x > 0.0 ? gChip : 0.75);
        diffuseColor.rgb *= 0.74 + 0.5 * broad;
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.10, 0.085, 0.075), primer * 0.85);
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.34, 0.34, 0.33), gChip);
        diffuseColor.rgb = mix(diffuseColor.rgb, mix(vec3(0.21, 0.065, 0.02), vec3(0.40, 0.16, 0.05), fine), gRust);
        // Mud climbs from the ground, with splashes above it and dust on flat tops
        float height = (vWorld.y - uLift) * 50.0;
        float low = ${spinning ? "0.62" : "1.0 - smoothstep(20.0, 150.0, height + (broad - 0.5) * 130.0)"};
        vec3 bent = vPart * vec3(0.05, 0.05, 0.034) + 1.6 * vec3(broad, fine, fbm(vPart * 0.04));
        float splash = smoothstep(0.60, 0.66, fbm(bent * 1.7 + 40.0) + 0.16 * (1.0 - smoothstep(70.0, 190.0, height)) - 0.06);
        gMud = clamp(uFinish.z * max(low * smoothstep(0.40, 0.60, fine + low * 0.20), splash * 0.8), 0.0, 1.0);
        float dust = uFinish.z * 0.5 * smoothstep(0.55, 0.95, vUp.y) * smoothstep(0.25, 0.65, fine);
        vec3 mud = mix(vec3(0.115, 0.070, 0.040), vec3(0.27, 0.185, 0.115), fbm(vPart * 0.07 + 3.0));
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.36, 0.27, 0.18), dust * (1.0 - gMud));
        diffuseColor.rgb = mix(diffuseColor.rgb, mud, gMud);
        // Relief uses gentler steps than the colours: the graphics chip measures slopes in 2 x 2
        // pixel blocks, and a sharp step would show them
        float chipped = uFinish.x * smoothstep(0.70, 0.94, worn);
        float caked = uFinish.z * low * smoothstep(0.30, 0.78, fine + low * 0.20);
        gHeight = (fine - chipped * 0.22) * uFinish.w + caked * (0.30 + 0.75 * fine) + splash * 0.12;`)
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        roughnessFactor = mix(roughnessFactor + (fine - 0.5) * 0.35, 0.36, gChip);
        roughnessFactor = clamp(mix(roughnessFactor, 0.93, max(gMud, gRust)), 0.12, 1.0);`)
      .replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
        metalnessFactor = mix(metalnessFactor, 0.95, gChip) * (1.0 - max(gMud, gRust * 0.9));`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        normal = bump(normal, -vViewPosition, gHeight * 0.014);`)
    m.userData.shader = shader;
  };
  m.customProgramCacheKey = () => `rugged-${spinning}`;
  return m;
}

/** Photographed soil, with tyre tracks pressed into the two wheel lines. */
export function soilMaterial(THREE, maps) {
  const m = new THREE.MeshStandardMaterial({ map: maps.color, normalMap: maps.normal, roughness: 1 });
  m.normalScale.set(1.5, 1.5);
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uNoise = noise(THREE);
    shader.uniforms.uArh = { value: maps.arh };
    shader.uniforms.uHole = { value: new THREE.Vector4(0, 0, 0, 0) };
    m.userData.shader = shader;
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vAt;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvAt = position * 50.0;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>
        varying vec3 vAt; uniform sampler2D uArh; uniform vec4 uHole; float gPress, gDamp; ${NOISE}`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        vec3 arh = texture2D(uArh, vMapUv).rgb;
        float across = abs(abs(vAt.z) - ${D.wheel.y.toFixed(1)});
        float side = sign(abs(vAt.z) - ${D.wheel.y.toFixed(1)});
        float track = (1.0 - smoothstep(13.0, 19.0, across + 4.0 * fbm(vAt * 0.06))) * smoothstep(0.25, 0.5, fbm(vAt * 0.012 + 5.0) + 0.12);
        float lug = smoothstep(0.35, 0.65, abs(fract((vAt.x + side * across * 0.55 + (side > 0.0 ? 10.5 : 0.0)) / 21.0) - 0.5) * 2.0);
        gPress = track * (0.35 + 0.65 * lug);
        gDamp = smoothstep(0.46, 0.66, fbm(vAt * 0.007 + 2.0));
        diffuseColor.rgb *= mix(vec3(1.0), vec3(0.62, 0.56, 0.52), gDamp) * (1.0 - 0.36 * gPress) * mix(0.62, 1.0, arh.r);
        float hole = length(vAt.xz - uHole.xy);
        diffuseColor.rgb *= mix(1.0, 0.35, uHole.w * (1.0 - smoothstep(4.0, 24.0, hole)));`)
      .replace("#include <roughnessmap_fragment>", "float roughnessFactor = mix(clamp(arh.g + 0.12, 0.0, 1.0), 0.62, gDamp * 0.8);")
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        normal = bump(normal, -vViewPosition, -gPress * 0.055);`);
  };
  return m;
}

/** Soft dust puffs, kicked up behind the wheels. */
export function dustMaterial(THREE) {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { uScale: { value: 600 } },
    vertexShader: /* glsl */ `
      attribute float life; attribute float size; varying float vLife; uniform float uScale;
      void main() {
        vLife = life;
        vec4 at = modelViewMatrix * vec4(position, 1.0);
        gl_PointSize = life > 0.0 ? size * (1.6 - life) * uScale / -at.z : 0.0;
        gl_Position = projectionMatrix * at;
      }`,
    fragmentShader: /* glsl */ `
      varying float vLife;
      void main() {
        float d = length(gl_PointCoord - 0.5) * 2.0;
        float a = pow(max(0.0, 1.0 - d), 1.8) * vLife * (1.0 - vLife) * 0.62;
        if (a < 0.004) discard;
        gl_FragColor = vec4(0.27, 0.175, 0.105, a * 0.8);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
}
