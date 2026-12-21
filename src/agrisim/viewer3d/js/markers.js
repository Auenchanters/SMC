// What a reading leaves in the field: the probe's hole and a wire survey flag beside it (with
// live wind-flutter cloth synced to the field wind), coloured by the moisture measured (grey:
// failed). Plus the next-stop ring, a clean reading ripple, the selected-reading ring, and the
// route driven so far. Everything sits on the ground.
import * as THREE from "three";
import { at } from "./data.js";
import { WIND_GLSL } from "./wind.js";

const FLAG_SIDE = 0.235; // m beside the probe hole: just outside the rover's tyres (track/2 + tyre/2 = 0.198)
const RIPPLE_MS = 1400;
const still = matchMedia("(prefers-reduced-motion: reduce)");

function makeFlagMaterial(colorHex, wind) {
  const mat = new THREE.MeshStandardMaterial({
    color: colorHex,
    roughness: 0.68,
    side: THREE.DoubleSide,
  });
  mat.customProgramCacheKey = () => "flag-cloth-v2";
  mat.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, wind.uniforms);
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${WIND_GLSL}`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>
        // Realistic cloth ripple anchored at x = 0 (wire pole) fluttering outward
        float pin = clamp(position.x / 0.088, 0.0, 1.0);
        vec3 wpFlag = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
        float freq = 5.5 + uWindStrength * 3.5;
        float wave = sin(uWindTime * freq - pin * 6.5 + wpFlag.x * 2.1 + wpFlag.z * 1.7) * 0.0075 * (0.35 + 0.85 * uWindStrength);
        float snap = sin(uWindTime * freq * 1.7 - pin * 12.0) * 0.002 * uWindStrength;
        transformed.z += (wave + snap) * pin * pin;
        transformed.y += sin(uWindTime * 2.2 + wpFlag.x) * 0.0016 * pin * uWindStrength;`,
      );
  };
  return mat;
}

export function buildMarkers(view, D, wind) {
  const { scene } = view;
  const g = (x, y) => D.ground(x, y);
  const wire = new THREE.CylinderGeometry(0.002, 0.002, 0.42, 6).translate(0, 0.21, 0);
  const cloth = new THREE.PlaneGeometry(0.085, 0.06, 8, 2).translate(0.0445, 0.37, 0);
  const holeGeo = new THREE.CircleGeometry(0.022, 16).rotateX(-Math.PI / 2);
  // From far away a flag is too thin to see, so a flat coloured dot fades in on the ground.
  const dotGeo = new THREE.CircleGeometry(0.09, 24).rotateX(-Math.PI / 2);
  const dotEdge = new THREE.RingGeometry(0.09, 0.11, 24).rotateX(-Math.PI / 2);
  const spoilGeo = new THREE.RingGeometry(0.02, 0.06, 20).rotateX(-Math.PI / 2);
  const wireMat = new THREE.MeshStandardMaterial({ color: 0x9aa0a6, metalness: 0.85, roughness: 0.35 });
  const holeMat = new THREE.MeshBasicMaterial({ color: 0x120b06, polygonOffset: true, polygonOffsetFactor: -6 });
  const spoilMat = new THREE.MeshStandardMaterial({
    color: 0x3a2617,
    roughness: 0.96,
    transparent: true,
    opacity: 0.72,
    polygonOffset: true,
    polygonOffsetFactor: -4,
    depthWrite: false,
  });

  const windYaw = Math.atan2(-wind.dir.y, wind.dir.x);
  const pins = D.stops.map((s) => {
    const group = new THREE.Group();
    const flag = new THREE.Group();
    const stake = new THREE.Mesh(wire, wireMat);
    const head = new THREE.Mesh(cloth, makeFlagMaterial(s.v == null ? 0x8a8f94 : 0xffffff, wind));
    stake.castShadow = head.castShadow = true;
    head.userData.stop = s;
    flag.add(stake, head);
    flag.position.copy(at(s.x, s.y + FLAG_SIDE, g(s.x, s.y + FLAG_SIDE)));
    flag.rotation.set((D.rand() - 0.5) * 0.1, windYaw + (D.rand() - 0.5) * 0.25, (D.rand() - 0.5) * 0.1);
    const hole = new THREE.Mesh(holeGeo, holeMat);
    const spoil = new THREE.Mesh(spoilGeo, spoilMat);
    hole.position.copy(at(s.x, s.y, g(s.x, s.y) + 0.004));
    spoil.position.copy(hole.position).setY(hole.position.y - 0.001);
    const dot = new THREE.Mesh(dotGeo, new THREE.MeshBasicMaterial({ color: s.v == null ? 0x8a8f94 : 0xffffff, transparent: true, depthWrite: false }));
    const ring = new THREE.Mesh(dotEdge, new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, depthWrite: false }));
    dot.add(ring);
    dot.position.copy(at(s.x, s.y, g(s.x, s.y) + 0.035));
    dot.userData.stop = s;
    group.add(flag, hole, spoil, dot);
    group.visible = false;
    scene.add(group);
    return { group, flag, head, dot };
  });

  const nextRing = new THREE.Mesh(
    new THREE.RingGeometry(0.13, 0.175, 40).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.85, depthWrite: false }),
  );
  const P = D.path;
  const trail = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints(P.x.map((x, i) => at(x, P.y[i], g(x, P.y[i]) + 0.018))),
    new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.42 }),
  );
  const ripple = new THREE.Mesh(
    new THREE.RingGeometry(0.17, 0.195, 48).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false }),
  );
  const selRing = new THREE.Mesh(
    new THREE.RingGeometry(0.2, 0.245, 48).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.95, depthWrite: false }),
  );
  ripple.visible = selRing.visible = false;
  scene.add(nextRing, trail, ripple, selRing);
  let rippleAge = RIPPLE_MS;
  let rippleStop = null;
  let lastK = 0;
  let selected = null;
  const tmpCol = new THREE.Color();
  const tmpPos = new THREE.Vector3();

  return {
    pins,
    trail,
    nextRing,
    visible: true,
    colour(fn) {
      for (const s of D.stops) {
        if (s.v == null) continue;
        fn(s.v, pins[s.i].head.material.color);
        fn(s.v, pins[s.i].dot.material.color);
      }
    },
    select(i) {
      selected = i;
    },
    resetEffects() {
      rippleAge = RIPPLE_MS;
      ripple.visible = false;
    },
    update({ t, envTime, envDt, playing, scrubbed, state, k, markScale }) {
      if (scrubbed) rippleAge = RIPPLE_MS;
      if (playing && !scrubbed && k === lastK + 1 && !still.matches) {
        rippleStop = D.stops[k - 1];
        rippleAge = 0;
        ripple.material.color.copy(rippleStop.v == null ? tmpCol.set(0x8a8f94) : pins[rippleStop.i].dot.material.color);
        ripple.position.copy(at(rippleStop.x, rippleStop.y, g(rippleStop.x, rippleStop.y) + 0.04));
      } else if (playing && rippleAge < RIPPLE_MS) {
        rippleAge += envDt * 1000;
      }
      lastK = k;
      const rf = rippleAge / RIPPLE_MS;
      ripple.visible = this.visible && rf < 1;
      if (ripple.visible) {
        ripple.scale.setScalar((1 + 2.2 * (1 - (1 - rf) ** 3)) * Math.min(markScale, 2));
        ripple.material.opacity = 0.85 * (1 - rf) ** 2;
      }
      const sel = selected == null ? null : D.stops[selected];
      selRing.visible = this.visible && !!sel && sel.reveal <= t;
      if (selRing.visible) {
        tmpPos.set(sel.x, g(sel.x, sel.y) + 0.045, -sel.y);
        selRing.position.copy(tmpPos);
        selRing.scale.setScalar(markScale);
      }
      const far = Math.min(1, Math.max(0, (markScale - 1.3) / 1.2));
      const curWindYaw = Math.atan2(-wind.dir.y, wind.dir.x);
      pins.forEach((p, i) => {
        p.group.visible = this.visible && D.stops[i].reveal <= t;
        if (!p.group.visible) return;
        p.flag.scale.setScalar(Math.min(markScale, 1.6));
        p.flag.rotation.y = curWindYaw;
        p.dot.visible = far > 0;
        p.dot.scale.setScalar(markScale);
        p.dot.material.opacity = far;
        p.dot.children[0].material.opacity = far;
      });
      const next = !state && k < D.N ? D.stops[k] : null;
      nextRing.visible = this.visible && !!next;
      if (next) {
        tmpPos.set(next.x, g(next.x, next.y) + 0.025, -next.y);
        nextRing.position.copy(tmpPos);
        nextRing.scale.setScalar(still.matches ? 1 : 1 + 0.08 * Math.sin(envTime * 3.0));
      }
    },
    setTrailIndex(index) {
      trail.geometry.setDrawRange(0, index);
    },
  };
}
