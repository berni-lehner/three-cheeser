import * as THREE from 'three';
import { createPost } from './post.js';

const META = { title: 'Sunset Drive', width: 1920, height: 1080, fps: 60, duration: 20 };
window.__meta = META;
const { width: W, height: H, duration: DURATION } = META;

// ---- helpers (pure)
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, p) => a + (b - a) * p;
const prog = (t, a, b) => clamp((t - a) / (b - a));
const easeOutCubic = p => 1 - Math.pow(1 - p, 3);
const easeInOutCubic = p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
function mulberry32(a) {
  return () => {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

// ---- renderer / scene / camera
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color('#0a0014');
const camera = new THREE.PerspectiveCamera(40, W / H, 0.1, 600);
scene.add(camera);

// ---- constants
const VP = new THREE.Vector3(0, 0, -250);   // vanishing point on ground
const SUN_POS = new THREE.Vector3(0, 10, -250);
const MAX_GRID_DIST = 280;

// ---- stars (800 points, seeded)
const starCount = 800;
const sPos = new Float32Array(starCount * 3);
const sCol = new Float32Array(starCount * 3);
{
  const r = mulberry32(7);
  for (let i = 0; i < starCount; i++) {
    const theta = r() * Math.PI * 2;
    const phi = Math.acos(2 * r() - 1);
    const rad = 200 + r() * 150;
    sPos[i * 3]     = rad * Math.sin(phi) * Math.cos(theta);
    sPos[i * 3 + 1] = Math.abs(rad * Math.cos(phi)) + 5;
    sPos[i * 3 + 2] = rad * Math.sin(phi) * Math.sin(theta) - 100;
    const cyan = r() < 0.3;
    if (cyan) { sCol[i*3] = 0; sCol[i*3+1] = 0.94; sCol[i*3+2] = 1; }
    else      { sCol[i*3] = 0.85; sCol[i*3+1] = 0.85; sCol[i*3+2] = 1; }
  }
}
const starGeo = new THREE.BufferGeometry();
starGeo.setAttribute('position', new THREE.BufferAttribute(sPos, 3));
starGeo.setAttribute('color', new THREE.BufferAttribute(sCol, 3));
const starMat = new THREE.PointsMaterial({
  size: 2, vertexColors: true, sizeAttenuation: true,
  transparent: true, opacity: 0.5,
  blending: THREE.AdditiveBlending, depthWrite: false,
});
const stars = new THREE.Points(starGeo, starMat);
scene.add(stars);

// ---- grid (LineSegments with draw-on shader)
{
  const positions = [];
  const dists = [];
  const segs = 50;

  // longitudinal lines (along z), x = -20..20 step 2
  for (let x = -20; x <= 20; x += 2) {
    for (let i = 0; i < segs; i++) {
      const z0 = -250 + (i / segs) * 270;
      const z1 = -250 + ((i + 1) / segs) * 270;
      positions.push(x, 0, z0, x, 0, z1);
      dists.push(Math.hypot(x, z0 + 250), Math.hypot(x, z1 + 250));
    }
  }
  // lateral lines (along x), z = -250..0 step 5
  for (let z = -250; z <= 0; z += 5) {
    for (let i = 0; i < segs; i++) {
      const x0 = -50 + (i / segs) * 100;
      const x1 = -50 + ((i + 1) / segs) * 100;
      positions.push(x0, 0, z, x1, 0, z);
      dists.push(Math.hypot(x0, z + 250), Math.hypot(x1, z + 250));
    }
  }

  const gridGeo = new THREE.BufferGeometry();
  gridGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  gridGeo.setAttribute('aDist', new THREE.Float32BufferAttribute(dists, 1));

  const gridMat = new THREE.ShaderMaterial({
    uniforms: {
      uDrawOn:  { value: 0 },
      uMaxDist: { value: MAX_GRID_DIST },
      uColor:   { value: new THREE.Color('#ff2d95').multiplyScalar(4) },
    },
    vertexShader: `
      attribute float aDist;
      uniform float uDrawOn;
      uniform float uMaxDist;
      varying float vVis;
      void main() {
        vVis = step(aDist, uDrawOn * uMaxDist);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      varying float vVis;
      void main() {
        if (vVis < 0.5) discard;
        gl_FragColor = vec4(uColor, 1.0);
      }
    `,
    depthWrite: false,
  });
  scene.add(new THREE.LineSegments(gridGeo, gridMat));
  // store reference for updater
  scene.userData.gridMat = gridMat;
}

// ---- mountains (4 ridge layers, both sides)
const mountainLayers = [
  { z: -20,  color: '#ff2d95', seed: 101 },
  { z: -50,  color: '#00f0ff', seed: 202 },
  { z: -80,  color: '#ff2d95', seed: 303 },
  { z: -110, color: '#00f0ff', seed: 404 },
];
for (const L of mountainLayers) {
  for (const side of [-1, 1]) {
    const r = mulberry32(L.seed + (side > 0 ? 1000 : 0));
    const pts = [];
    const n = 35;
    for (let i = 0; i <= n; i++) {
      const x = side * (3 + (i / n) * 27);
      const y = 2 + r() * 4 + (r() < 0.3 ? r() * 5 : 0);
      pts.push(new THREE.Vector3(x, y, L.z));
    }
    const geo = new THREE.BufferGeometry().setFromPoints(pts);
    const mat = new THREE.LineBasicMaterial({
      color: new THREE.Color(L.color).multiplyScalar(3),
      toneMapped: false,
    });
    scene.add(new THREE.Line(geo, mat));
  }
}

// ---- sun (circle + gradient/slat shader)
const sunGeo = new THREE.CircleGeometry(15, 64);
const sunMat = new THREE.ShaderMaterial({
  uniforms: {
    uTop:    { value: new THREE.Color('#ff6b35') },
    uBot:    { value: new THREE.Color('#ffd700') },
    uBright: { value: 5.0 },
  },
  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: `
    uniform vec3 uTop;
    uniform vec3 uBot;
    uniform float uBright;
    varying vec2 vUv;
    void main() {
      vec3 col = mix(uBot, uTop, vUv.y);
      // 7 slat gaps, stronger in lower half
      float gap = 0.0;
      for (int i = 0; i < 7; i++) {
        float fi = float(i);
        float center = (fi + 0.5) / 7.0;
        float d = abs(vUv.y - center);
        gap += step(d, 0.04);
      }
      float mask = smoothstep(0.55, 0.0, vUv.y) * 0.85 + 0.15;
      col *= (1.0 - gap * mask);
      gl_FragColor = vec4(col * uBright, 1.0);
    }
  `,
  side: THREE.DoubleSide,
  depthWrite: false,
});
const sun = new THREE.Mesh(sunGeo, sunMat);
sun.position.copy(SUN_POS);
scene.add(sun);

// ---- camera (pure function of t)
function camAt(t) {
  const p = easeInOutCubic(clamp(t / 19, 0, 1));
  const camZ = 80 * p;
  const pos = new THREE.Vector3(0, 2, -camZ);

  const yaw = THREE.MathUtils.degToRad(2 * Math.sin(2 * Math.PI * t / 20));
  const toSun = SUN_POS.clone().sub(pos);
  const cY = Math.cos(yaw), sY = Math.sin(yaw);
  const dir = new THREE.Vector3(
    toSun.x * cY - toSun.z * sY,
    toSun.y,
    toSun.x * sY + toSun.z * cY
  );
  return { pos, tgt: pos.clone().add(dir) };
}

// ---- updaters (each pure in t)
const updaters = [
  (t) => { scene.userData.gridMat.uniforms.uDrawOn.value = easeOutCubic(prog(t, 0, 4)); },
  (t) => { starMat.opacity = lerp(0.3, 0.55, easeOutCubic(prog(t, 0, 4))); },
  (t) => { const s = lerp(1.0, 3.5, easeInOutCubic(clamp(t / 20, 0, 1))); sun.scale.set(s, s, 1); },
];

// ---- post chain
const POST = [
  { type: 'bloom', id: 'core', intensity: 2.0, threshold: 1.0, radius: 0.4, levels: 5 },
  { type: 'bloom', id: 'halo', intensity: 1.0, threshold: 1.0, radius: 0.9, levels: 8 },
  { type: 'toneMapping', mode: 'NEUTRAL' },
  { type: 'hueSaturation', saturation: 0.25 },
  { type: 'chromaticAberration', offset: 0.0008 },
  { type: 'vignette', offset: 0.3, darkness: 0.5 },
  { type: 'scanline', density: 1.5, opacity: 0.12, blend: 'overlay' },
  { type: 'noise', opacity: 0.08, blend: 'overlay' },
];
const post = await createPost(renderer, scene, camera, {
  width: W, height: H, samples: 4, effects: POST,
});

// ---- frame
function renderFrame(t) {
  for (const u of updaters) u(t);
  const c = camAt(t);
  camera.position.copy(c.pos);
  camera.lookAt(c.tgt);
  camera.updateMatrixWorld(true);

  let fade = 1;
  if (t < 1.5) fade = t / 1.5;
  if (t > 19.5) fade = (20 - t) / 0.5;
  fade = clamp(fade, 0, 1);

  post.render(t, { fade });
}
window.renderFrame = renderFrame;

// ---- ready
window.__ready = (async () => {
  renderFrame(0);
  renderer.getContext().finish();
  return true;
})();

const qp = new URLSearchParams(location.search);
if (qp.has('t')) window.__ready.then(() => renderFrame(parseFloat(qp.get('t'))));
