// Renderer, camera, diurnal solar lighting, dynamic storm sky/haze, and image quality.
//
// A photographed CC0 sky (assets/sky/) supplies realistic image-based lighting (IBL), while its
// sun becomes a directional shadow-casting key light. When the physical diurnal model is active,
// sun elevation and colour temperature follow solar time; during rain, a procedural storm-cloud
// sky dome and cool overcast fog roll in smoothly; on hot dry afternoons, warm arid dust haze
// deepens near the horizon. Medium and High add GTAO ambient occlusion, 4x MSAA, AgX tone mapping,
// and natural filmic colour grading.
import * as THREE from "three";
import { HDRLoader } from "three/addons/loaders/HDRLoader.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";

// Natural camera-like finish: crisp sunlit highlights, subtle warm/cool colour separation, gentle vignette.
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null },
    uContrast: { value: 1.04 },
    uSaturation: { value: 1.05 },
    uVignette: { value: 0.14 },
    uWarmth: { value: 0.025 }, // positive in warm desert sun, slightly negative in overcast rain
  },
  vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
  fragmentShader: `uniform sampler2D tDiffuse; uniform float uContrast, uSaturation, uVignette, uWarmth; varying vec2 vUv;
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      float l = dot(c.rgb, vec3(0.2126, 0.7152, 0.0722));
      vec3 col = mix(vec3(l), c.rgb, uSaturation);
      // Subtle sunlit highlight warmth and cool shadow fill for organic depth
      vec3 warmTint = vec3(1.0 + uWarmth, 1.0 + uWarmth * 0.25, 1.0 - uWarmth * 1.1);
      vec3 coolTint = vec3(1.0 - uWarmth * 0.45, 1.0, 1.0 + uWarmth * 0.75);
      col *= mix(coolTint, warmTint, smoothstep(0.12, 0.75, l));
      col = (col - 0.5) * uContrast + 0.5;
      vec2 d = vUv - 0.5;
      col *= 1.0 - uVignette * dot(d, d) * 1.5;
      gl_FragColor = vec4(clamp(col, 0.0, 1.0), c.a);
    }`,
};

const SKY = "assets/sky/kloofendal_48d_partly_cloudy_puresky_2k.hdr";
const SKY_TURN = THREE.MathUtils.degToRad(-35); // turns the sky so the sun rakes across the plant rows
const SUN_CAP = 40; // sky pixels brighter than this are the sun disc: carried by the directional light

export const QUALITY = {
  low: { label: "Low", pixelRatio: 1, shadowMap: 2048, post: false },
  medium: { label: "Medium", pixelRatio: 1.5, shadowMap: 4096, post: true, aoSamples: 8 },
  high: { label: "High", pixelRatio: 2, shadowMap: 4096, post: true, aoSamples: 16 },
};

/** Sun direction (in the photo's frame) and horizon colour, read from the sky's pixels. */
function readSky(image) {
  const { data, width: w, height: h } = image;
  const isHalf = data instanceof Uint16Array;
  const val = (idx) => (isHalf ? THREE.DataUtils.fromHalfFloat(data[idx]) : data[idx]);
  let best = -1;
  let bi = 0;
  const horizon = [0, 0, 0];
  let hn = 0;
  for (let row = 0; row < h / 2; row++) {
    const elevation = 90 - ((row + 0.5) / h) * 180;
    for (let x = 0; x < w; x++) {
      const i = (row * w + x) * 4;
      const r = val(i);
      const g = val(i + 1);
      const b = val(i + 2);
      const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      if (lum > best) {
        best = lum;
        bi = row * w + x;
      }
      if (elevation < 4) {
        horizon[0] += r;
        horizon[1] += g;
        horizon[2] += b;
        hn++;
      }
    }
  }
  const u = ((bi % w) + 0.5) / w;
  const v = 1 - (Math.floor(bi / w) + 0.5) / h;
  const phi = (u - 0.5) * 2 * Math.PI;
  const el = (v - 0.5) * Math.PI;
  const sun = new THREE.Vector3(Math.cos(el) * Math.cos(phi), Math.sin(el), Math.cos(el) * Math.sin(phi));
  return { sun, horizon: new THREE.Color(horizon[0] / hn, horizon[1] / hn, horizon[2] / hn) };
}

/** The sky for IBL lighting: sun disc capped and lower hemisphere filled with warm arid earth bounce. */
function lightingSky(image, horizon) {
  const { data, width: w, height: h } = image;
  const isHalf = data instanceof Uint16Array;
  const out = new Float32Array(w * h * 4);
  const ground = [0.50, 0.36, 0.24].map((c, i) => c * [horizon.r, horizon.g, horizon.b][i] * 0.65);
  for (let row = 0; row < h; row++) {
    for (let x = 0; x < w; x++) {
      const i = (row * w + x) * 4;
      if (row >= h / 2) {
        out[i] = ground[0];
        out[i + 1] = ground[1];
        out[i + 2] = ground[2];
        out[i + 3] = 1;
        continue;
      }
      let r = isHalf ? THREE.DataUtils.fromHalfFloat(data[i]) : data[i];
      let g = isHalf ? THREE.DataUtils.fromHalfFloat(data[i + 1]) : data[i + 1];
      let b = isHalf ? THREE.DataUtils.fromHalfFloat(data[i + 2]) : data[i + 2];
      const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      if (lum > SUN_CAP) {
        const s = SUN_CAP / lum;
        r *= s;
        g *= s;
        b *= s;
      }
      out[i] = r;
      out[i + 1] = g;
      out[i + 2] = b;
      out[i + 3] = 1;
    }
  }
  const tex = new THREE.DataTexture(out, w, h, THREE.RGBAFormat, THREE.FloatType);
  tex.mapping = THREE.EquirectangularReflectionMapping;
  tex.flipY = true;
  tex.needsUpdate = true;
  return tex;
}

/** Procedural dynamic storm-cloud & arid horizon-haze sky veil (renders over HDRI when clouds/dust rise). */
function createSkyVeil() {
  const uniforms = {
    uTime: { value: 0 },
    uCloud: { value: 0 },
    uDustHaze: { value: 0.18 },
    uWindDir: { value: new THREE.Vector2(0.85, 0.52) },
    uSunDir: { value: new THREE.Vector3(0.5, 0.7, 0.5) },
  };
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    transparent: true,
    depthWrite: false,
    fog: false,
    uniforms,
    vertexShader: `
      varying vec3 vDir;
      void main() {
        vDir = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      uniform float uTime, uCloud, uDustHaze;
      uniform vec2 uWindDir;
      uniform vec3 uSunDir;
      varying vec3 vDir;
      float hash(vec2 p) {
        vec3 p3 = fract(vec3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return fract((p3.x + p3.y) * p3.z);
      }
      float noise(vec2 p) {
        vec2 i = floor(p), f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(mix(hash(i), hash(i + vec2(1, 0)), u.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), u.x), u.y);
      }
      float fbm(vec2 p) {
        float v = 0.0, a = 0.5;
        for (int i = 0; i < 4; i++) { v += a * noise(p); p = p * 2.04 + vec2(11.3, 7.1); a *= 0.5; }
        return v;
      }
      void main() {
        vec3 d = normalize(vDir);
        float y = max(d.y, 0.02);
        // Project ray onto an overcast cloud deck scrolling with the wind
        vec2 cloudUv = d.xz / (y + 0.16) * 0.65 - uWindDir * uTime * 0.015;
        float n = fbm(cloudUv * 2.1);
        float n2 = fbm(cloudUv * 4.5 + vec2(n * 0.9, -uTime * 0.008));
        float strata = smoothstep(0.25, 0.82, n * 0.65 + n2 * 0.35);
        // Storm cloud lighting: darker underbellies, muted slate-silver tops
        vec3 stormDark = vec3(0.14, 0.17, 0.21);
        vec3 stormLight = vec3(0.42, 0.46, 0.52);
        float sunHalo = pow(max(dot(d, normalize(uSunDir)), 0.0), 6.0);
        vec3 stormCol = mix(stormDark, stormLight, strata * 0.8 + 0.15) + vec3(0.12, 0.13, 0.14) * sunHalo * (1.0 - uCloud * 0.7);
        // Warm arid horizon dust band near y = 0 in clear desert air
        float horizBand = exp(-max(d.y, 0.0) * 9.5) * smoothstep(-0.08, 0.01, d.y);
        vec3 dustCol = vec3(0.84, 0.74, 0.60) + vec3(0.25, 0.18, 0.08) * sunHalo;
        float cloudAlpha = uCloud * (0.74 + 0.22 * strata) * smoothstep(-0.04, 0.08, d.y);
        float dustAlpha = uDustHaze * horizBand * (1.0 - uCloud * 0.85);
        vec3 col = mix(dustCol, stormCol, clamp(cloudAlpha / max(cloudAlpha + dustAlpha, 0.001), 0.0, 1.0));
        float alpha = clamp(max(cloudAlpha, dustAlpha), 0.0, 0.94);
        if (alpha < 0.004) discard;
        gl_FragColor = vec4(col, alpha);
      }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), mat);
  mesh.renderOrder = -1;
  mesh.frustumCulled = false;
  return { mesh, uniforms };
}

// Look-dev overrides, e.g. ?sun=7&sky=0.7&exposure=1.0 (for tuning only).
const tune = new URLSearchParams(location.search);
const knob = (name, value) => (tune.has(name) ? Number(tune.get(name)) : value);

export async function createView(D, qualityName = "medium") {
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  const viewport = document.getElementById("view");
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.AgXToneMapping;
  const baseExposure = knob("exposure", 0.96);
  renderer.toneMappingExposure = baseExposure;
  viewport.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, 1, 0.05, 6000);

  // Sky and image-based light (HalfFloatType halves CPU/GPU HDR texture RAM vs FloatType).
  const hdr = await new HDRLoader().setDataType(THREE.HalfFloatType).loadAsync(SKY);
  // A zero-copy view gives native half-float conversion on supporting browsers.
  // Keep the original Uint16Array on the GPU texture and on older browsers.
  const { data } = hdr.image;
  const pixels = data instanceof Uint16Array && typeof Float16Array !== "undefined"
    ? { ...hdr.image, data: new Float16Array(data.buffer, data.byteOffset, data.length) }
    : hdr.image;
  const { sun: sunInPhoto, horizon } = readSky(pixels);
  hdr.mapping = THREE.EquirectangularReflectionMapping;
  scene.background = hdr;
  scene.backgroundRotation.set(0, SKY_TURN, 0);
  scene.environmentRotation.set(0, SKY_TURN, 0);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const lightSky = lightingSky(pixels, horizon);
  scene.environment = pmrem.fromEquirectangular(lightSky).texture;
  lightSky.dispose();
  pmrem.dispose();
  const baseEnv = knob("sky", 0.68);
  scene.environmentIntensity = baseEnv;

  // Warm arid horizon fog that shifts smoothly to cool misty rain fog during storms.
  const clearFogColor = horizon.clone().lerp(new THREE.Color(0xdcc7aa), 0.32);
  const stormFogColor = new THREE.Color(0x5d6773);
  const hotFogColor = new THREE.Color(0xe0c49a);
  scene.fog = new THREE.FogExp2(clearFogColor.clone(), 0.0042);

  // Base sun direction from the HDR sky photo.
  const baseSunDir = sunInPhoto.clone().applyEuler(new THREE.Euler(0, -SKY_TURN, 0)).normalize();
  const sunDir = baseSunDir.clone();
  const baseSun = knob("sun", 7.4);
  const sun = new THREE.DirectionalLight(0xfff1dc, baseSun);
  sun.castShadow = true;
  sun.shadow.bias = -0.00025;
  sun.shadow.normalBias = 0.012;
  sun.shadow.radius = 2.4;
  Object.assign(sun.shadow.camera, { near: 1, far: 140 });
  scene.add(sun, sun.target);

  // Subtle warm soil-bounce hemisphere fill so deep foliage undersides never crush to pure black.
  const bounce = new THREE.HemisphereLight(0xb8d4f0, 0x7c5738, 0.22);
  scene.add(bounce);

  const skyVeil = createSkyVeil();
  scene.add(skyVeil.mesh);

  // Lazy post-processing pipeline: allocated only when Medium/High quality is active.
  const gtaoSkip = new Set([skyVeil.mesh]);
  let composer = null;
  let gtao = null;
  let grade = null;
  let postTarget = null;
  function ensurePost() {
    if (composer) return;
    const w = Math.max(1, viewport.clientWidth);
    const h = Math.max(1, viewport.clientHeight);
    postTarget = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, samples: 4 });
    composer = new EffectComposer(renderer, postTarget);
    composer.addPass(new RenderPass(scene, camera));
    gtao = new GTAOPass(scene, camera, w, h);
    gtao.blendIntensity = 0.85;
    // Exclude alpha-tested foliage cards, sky veil, and transparent particles from GTAO's solid
    // normal/depth override pass so transparent card corners never cast rectangular AO halos on the sky.
    const rawGtaoRender = gtao.render.bind(gtao);
    gtao.render = (r, wr, rb, d, m) => {
      const prev = [];
      for (const obj of gtaoSkip) {
        prev.push([obj, obj.visible]);
        obj.visible = false;
      }
      rawGtaoRender(r, wr, rb, d, m);
      for (const [obj, vis] of prev) obj.visible = vis;
    };
    composer.addPass(gtao);
    composer.addPass(new OutputPass());
    grade = new ShaderPass(GradeShader);
    composer.addPass(grade);
  }

  let q = QUALITY[qualityName] ?? QUALITY.medium;
  const resize = () => {
    const w = viewport.clientWidth;
    const h = viewport.clientHeight;
    if (w < 1 || h < 1) return; // hidden tab or collapsed container
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    const ratio = Math.min(devicePixelRatio, q.pixelRatio);
    renderer.setPixelRatio(ratio);
    renderer.setSize(w, h);
    if (composer && q.post) {
      composer.setPixelRatio(ratio);
      composer.setSize(w, h);
    }
  };
  function setQuality(name) {
    q = QUALITY[name] ?? q;
    if (sun.shadow.mapSize.x !== q.shadowMap) {
      sun.shadow.mapSize.setScalar(q.shadowMap);
      sun.shadow.map?.dispose();
      sun.shadow.map = null;
    }
    if (q.post) {
      ensurePost();
      gtao.updateGtaoMaterial({ radius: 0.24, distanceExponent: 1.35, thickness: 1.15, scale: 1.0, samples: q.aoSamples });
      gtao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
    }
    resize();
  }
  new ResizeObserver(resize).observe(viewport);
  setQuality(qualityName);

  // Texel-snapped camera-tracking shadow frustum (sharp up close, broad from overhead, zero shimmer).
  const light = new THREE.Matrix4();
  const lightInv = new THREE.Matrix4();
  const p = new THREE.Vector3();
  const upVec = new THREE.Vector3(0, 1, 0);
  const zeroVec = new THREE.Vector3();
  function aimShadows(focus, distance) {
    const half = 3 * 1.25 ** Math.round(Math.log(THREE.MathUtils.clamp(distance * 1.05, 3, 30) / 3) / Math.log(1.25));
    const cam = sun.shadow.camera;
    if (cam.right !== half) {
      Object.assign(cam, { left: -half, right: half, top: half, bottom: -half });
      cam.updateProjectionMatrix();
    }
    light.lookAt(sunDir, zeroVec, upVec);
    lightInv.copy(light).invert();
    const texel = (2 * half) / sun.shadow.mapSize.x;
    p.copy(focus).applyMatrix4(lightInv);
    p.x = Math.round(p.x / texel) * texel;
    p.y = Math.round(p.y / texel) * texel;
    p.applyMatrix4(light);
    sun.target.position.copy(p);
    sun.position.copy(p).addScaledVector(sunDir, 70);
  }

  const warmSunCol = new THREE.Color(0xffd29d);
  const noonSunCol = new THREE.Color(0xfff4e4);
  const stormSunCol = new THREE.Color(0xc2d0e0);
  const tmpCol = new THREE.Color();
  const tmpFog = new THREE.Color();

  /** Update diurnal sun angle, overcast clouds, storm lighting, and arid dust haze. */
  function setAtmosphere({ t = 0, cloud = 0, dryHaze = 0.2, wallSeconds = 0, windDir = null } = {}) {
    let sunElevFactor = 1.0;
    if (D.PHYS && D.PHYS.diurnal) {
      const hour = D.hourAt(t);
      // Solar arc 06:30 -> 17:30; clamp to keep clear daylight readability
      const frac = THREE.MathUtils.clamp((hour - 6.0) / 12.0, 0.08, 0.92);
      const elev = THREE.MathUtils.degToRad(16 + Math.sin(frac * Math.PI) * 46);
      const azim = THREE.MathUtils.degToRad(-65 + frac * 130);
      sunDir.set(Math.cos(elev) * Math.cos(azim), Math.sin(elev), Math.cos(elev) * Math.sin(azim)).normalize();
      sunElevFactor = THREE.MathUtils.clamp(Math.sin(elev) / Math.sin(THREE.MathUtils.degToRad(48)), 0.55, 1.12);
    } else {
      sunDir.copy(baseSunDir);
    }
    const lowSun = 1.0 - THREE.MathUtils.smoothstep(sunDir.y, 0.26, 0.65);
    tmpCol.copy(noonSunCol).lerp(warmSunCol, lowSun * 0.72 + dryHaze * 0.22).lerp(stormSunCol, cloud * 0.85);
    sun.color.copy(tmpCol);
    sun.intensity = baseSun * sunElevFactor * (1 - 0.84 * cloud);
    scene.environmentIntensity = baseEnv * (1 - 0.42 * cloud);
    bounce.intensity = 0.22 * (1 - 0.35 * cloud);
    renderer.toneMappingExposure = baseExposure * (1 + 0.08 * cloud);

    // Fog colour & density respond to arid heat haze vs rain curtain mist
    tmpFog.copy(clearFogColor).lerp(hotFogColor, dryHaze * 0.6).lerp(stormFogColor, cloud);
    scene.fog.color.copy(tmpFog);
    scene.fog.density = 0.0038 + dryHaze * 0.0022 + cloud * 0.0115;

    // Sky veil cloud deck & horizon haze
    skyVeil.mesh.position.copy(camera.position);
    skyVeil.uniforms.uTime.value = wallSeconds;
    skyVeil.uniforms.uCloud.value = cloud;
    skyVeil.uniforms.uDustHaze.value = 0.16 + dryHaze * 0.45;
    skyVeil.uniforms.uSunDir.value.copy(sunDir);
    if (windDir) skyVeil.uniforms.uWindDir.value.copy(windDir);

    // Subtle filmic grade warmth shift
    if (grade) {
      grade.uniforms.uWarmth.value = THREE.MathUtils.lerp(0.025 + dryHaze * 0.025 + lowSun * 0.02, -0.02, cloud);
      grade.uniforms.uSaturation.value = THREE.MathUtils.lerp(1.05, 0.92, cloud);
    }
  }

  return {
    renderer,
    scene,
    camera,
    sunDir,
    sun,
    setQuality,
    setAtmosphere,
    skipGtao(obj) {
      if (obj) gtaoSkip.add(obj);
    },
    get quality() {
      return q;
    },
    aimShadows,
    render() {
      if (q.post && composer) composer.render();
      else renderer.render(scene, camera);
    },
  };
}
