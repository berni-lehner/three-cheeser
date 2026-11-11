// "Neon valley" — 20 s synthwave fly-through of a wireframe valley toward a striped sun.
// Every frame is a pure function of t (seconds); window.renderFrame(t) renders it synchronously.

import * as THREE from 'three';
import { createPost } from './post.js';

const META = { title: 'Neon valley', width: 1920, height: 1080, fps: 60, duration: 20 };
window.__meta = META;
const { width: W, height: H, duration: DURATION } = META;
const V3 = THREE.Vector3;

// ---------------------------------------------------------------- flight path
const SPEED = 9.0;                                   // world units per second along -z
const CELL = 1.0;                                    // grid cell size
const camZ = t => -SPEED * t;
// valley centre line; mirrored in GLSL (keep both in sync)
const valleyX = z => 2.5 * Math.sin(z * 0.03) + 1.2 * Math.sin(z * 0.071 + 1.3);

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const prog = (t, a, b) => clamp((t - a) / (b - a));
const smooth = p => p * p * (3 - 2 * p);

// ---------------------------------------------------------------- renderer
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(70, W / H, 0.05, 900);
scene.add(camera);

// shared GLSL: hash/value noise/fbm and the valley centre line
const NOISE = `
  float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
  float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash12(i), hash12(i + vec2(1,0)), u.x), mix(hash12(i + vec2(0,1)), hash12(i + vec2(1,1)), u.x), u.y); }
  float fbm(vec2 p){ float a = 0.5, s = 0.0; for (int k = 0; k < 5; k++){ s += a * vnoise(p); p = p * 2.03 + vec2(17.1, 9.3); a *= 0.5; } return s; }
  float ridged(vec2 p){ float a = 0.5, s = 0.0; for (int k = 0; k < 4; k++){ float n = 1.0 - abs(2.0 * vnoise(p) - 1.0); s += a * n * n; p = p * 2.1 + vec2(5.3, 11.7); a *= 0.5; } return s; }
  float valleyX(float z){ return 2.5 * sin(z * 0.03) + 1.2 * sin(z * 0.071 + 1.3); }
`;

// ---------------------------------------------------------------- sky dome (camera-attached)
const SUN_DIR = new V3(0, Math.sin(THREE.MathUtils.degToRad(10.5)), -Math.cos(THREE.MathUtils.degToRad(10.5))).normalize();
const skyMat = new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, depthTest: false,
  uniforms: { uTime: { value: 0 }, uSun: { value: SUN_DIR } },
  vertexShader: `varying vec3 vDir; void main(){ vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `${NOISE}
    varying vec3 vDir; uniform float uTime; uniform vec3 uSun;
    void main(){
      vec3 d = normalize(vDir);
      float e = d.y;
      vec3 zenith = vec3(0.006, 0.004, 0.022), mid = vec3(0.040, 0.010, 0.075), hor = vec3(0.20, 0.030, 0.13);
      vec3 col = mix(mid, zenith, smoothstep(0.05, 0.75, e));
      col = mix(hor, col, smoothstep(-0.02, 0.22, e));
      float ang = acos(clamp(dot(d, uSun), -1.0, 1.0));
      col += vec3(1.00, 0.30, 0.22) * 0.16 * exp(-pow(ang / 0.30, 2.0));     // warm glow around the sun
      col += vec3(1.00, 0.25, 0.45) * 0.10 * exp(-pow(max(e, 0.0) / 0.07, 2.0)) * (0.6 + 0.4 * exp(-pow(ang / 0.9, 2.0)));
      // stars
      float az = atan(d.x, -d.z), el = asin(clamp(e, -1.0, 1.0));
      vec2 g = vec2(az, el) * 260.0; vec2 c = floor(g), f = fract(g) - 0.5;
      float h = hash12(c);
      if (h > 0.9955 && e > 0.12) {
        vec2 o = vec2(hash12(c + 3.1), hash12(c + 7.7)) - 0.5;
        float s = exp(-dot(f - o * 0.6, f - o * 0.6) * 60.0);
        float tw = 0.65 + 0.35 * sin(uTime * (1.5 + 3.0 * hash12(c + 1.3)) + h * 50.0);
        col += vec3(0.85, 0.85, 1.0) * s * tw * smoothstep(0.12, 0.35, e) * 1.2;
      }
      gl_FragColor = vec4(col, 1.0);
    }`,
});
const sky = new THREE.Mesh(new THREE.SphereGeometry(800, 64, 32), skyMat);
sky.renderOrder = -10; sky.frustumCulled = false;
scene.add(sky);

// ---------------------------------------------------------------- sun (striped disc + glow), camera-attached, world-fixed direction
const SUN_DIST = 600, SUN_R = SUN_DIST * Math.tan(THREE.MathUtils.degToRad(13.5));
const sunMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false,
  uniforms: { uTime: { value: 0 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `varying vec2 vUv; uniform float uTime;
    void main(){
      float r = length(vUv);
      float aa = fwidth(r) * 1.5;
      float disc = 1.0 - smoothstep(1.0 - aa, 1.0, r);
      float y = vUv.y;                                            // +1 top, -1 bottom
      vec3 top = vec3(1.00, 0.86, 0.20), midc = vec3(1.00, 0.42, 0.16), bot = vec3(0.92, 0.10, 0.50);
      vec3 col = y > 0.0 ? mix(midc, top, smoothstep(0.0, 0.8, y)) : mix(midc, bot, smoothstep(0.0, 0.95, -y));
      // stripes in the lower half: gaps get wider toward the bottom and slowly drift down
      float yy = clamp(-y + 0.22, 0.0, 1.4);
      float f = fract(yy * 6.0 + uTime * 0.22);
      float gap = mix(0.10, 0.62, smoothstep(0.0, 1.1, yy));
      float fw = fwidth(yy * 6.0) * 1.2;
      float stripe = mix(1.0, smoothstep(gap - fw, gap + fw, f), smoothstep(0.02, 0.10, yy));
      float a = disc * stripe;
      gl_FragColor = vec4(col * 0.92, a);
    }`,
});
const sunGlowMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `varying vec2 vUv;
    void main(){ float r = length(vUv) * 3.2;                     // disc edge at r = 1
      float g = exp(-pow(max(r - 0.95, 0.0) / 0.35, 1.6)) * 0.22 + exp(-r * r * 0.25) * 0.05;
      gl_FragColor = vec4(vec3(1.0, 0.45, 0.22) * g, 1.0); }`,
});
const sunGroup = new THREE.Group();
const sunGlow = new THREE.Mesh(new THREE.PlaneGeometry(SUN_R * 6.4, SUN_R * 6.4), sunGlowMat);
const sun = new THREE.Mesh(new THREE.PlaneGeometry(SUN_R * 2, SUN_R * 2), sunMat);
sunGlow.renderOrder = -9; sun.renderOrder = -8; sun.position.z = 1;
sun.name = 'sun'; sunGlow.name = 'sunGlow';                 // names: post-processing can select them (selectiveBloom)
sunGroup.add(sunGlow, sun);
scene.add(sunGroup);

// ---------------------------------------------------------------- distant mountain silhouette (camera-attached band, gap toward the sun)
const ridgeMat = new THREE.ShaderMaterial({
  transparent: true, depthWrite: false, side: THREE.BackSide,
  uniforms: { uTime: { value: 0 } },
  vertexShader: `varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `${NOISE}
    varying vec3 vP;
    void main(){
      float az = atan(vP.x, -vP.z);                               // 0 = toward the sun
      float prof = 0.18 + 0.82 * smoothstep(0.05, 0.42, abs(az));  // low in the middle: the valley gap
      float hgt = prof * (14.0 + 26.0 * ridged(vec2(az * 9.0, 1.7))) + 3.0 * fbm(vec2(az * 40.0, 0.3));
      float y = vP.y;
      float aa = fwidth(y) * 1.2;
      float inside = 1.0 - smoothstep(hgt - aa, hgt + aa, y);
      if (inside <= 0.0) discard;
      float rim = exp(-pow((hgt - y) / 1.6, 2.0));
      vec3 col = mix(vec3(0.030, 0.010, 0.050), vec3(0.11, 0.03, 0.10), smoothstep(-5.0, hgt, y));
      col += vec3(1.0, 0.35, 0.40) * rim * 0.55 * (0.5 + 0.5 * exp(-az * az * 6.0));
      gl_FragColor = vec4(col, inside);
    }`,
});
const ridgeGeo = new THREE.CylinderGeometry(420, 420, 140, 256, 1, true, Math.PI - 1.6, 3.2);   // front arc, y from -70 to 70
const ridge = new THREE.Mesh(ridgeGeo, ridgeMat);
ridge.renderOrder = -7; ridge.frustumCulled = false;
scene.add(ridge);

// ---------------------------------------------------------------- terrain: scrolling height field with a neon grid
const T_W = 150, T_D = 240, SEG_X = 240, SEG_Z = 384;
const DZ = T_D / SEG_Z;
const terrainGeo = new THREE.PlaneGeometry(T_W, T_D, SEG_X, SEG_Z);
terrainGeo.rotateX(-Math.PI / 2);
terrainGeo.translate(0, 0, -T_D / 2 + 12);                  // spans z from +12 (behind the camera) to -228 (ahead)
const terrainMat = new THREE.ShaderMaterial({
  extensions: { derivatives: true },
  uniforms: {
    uOffZ: { value: 0 }, uCamPos: { value: new V3() }, uTime: { value: 0 }, uCell: { value: CELL },
    uPink: { value: new THREE.Color(1.0, 0.20, 0.70).multiplyScalar(1.9) },
    uBlue: { value: new THREE.Color(0.33, 0.70, 1.0).multiplyScalar(1.9) },
    uHaze: { value: new THREE.Color(0.30, 0.045, 0.20) },
    uSun: { value: SUN_DIR },
  },
  vertexShader: `${NOISE}
    uniform float uOffZ; varying vec3 vW;
    float heightAt(float x, float z){
      float d = abs(x - valleyX(z));
      float w = smoothstep(4.6, 19.0, d);                        // 0 on the valley floor, 1 up on the walls
      float n = fbm(vec2(x, z) * 0.075);
      float r = ridged(vec2(x, z) * 0.045 + 3.0);
      float walls = pow(w, 1.3) * (6.0 + 16.0 * n) + w * w * r * 12.0;
      float floorBumps = 0.22 * (fbm(vec2(x, z) * 0.35) - 0.5) * (1.0 - w);
      return walls + floorBumps;
    }
    void main(){
      float x = position.x, z = position.z + uOffZ;
      vec3 p = vec3(x, heightAt(x, z), z);
      vW = p;
      gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
    }`,
  fragmentShader: `
    uniform vec3 uCamPos, uPink, uBlue, uHaze, uSun; uniform float uCell, uTime;
    varying vec3 vW;
    void main(){
      vec2 g = vW.xz / uCell;
      vec2 fw = fwidth(g);
      vec2 dl = abs(fract(g - 0.5) - 0.5) / max(fw, vec2(1e-5));
      float line = 1.0 - clamp(min(dl.x, dl.y) / 1.15, 0.0, 1.0);
      float dense = smoothstep(0.22, 0.75, max(fw.x, fw.y));          // grid too fine to draw: fade it into haze
      float dist = length(vW - uCamPos);
      float fogF = smoothstep(55.0, 215.0, dist);
      // facet shading of the dark fill (normal from derivatives)
      vec3 n = normalize(cross(dFdx(vW), dFdy(vW)));
      if (n.y < 0.0) n = -n;
      float lam = max(dot(n, normalize(uSun + vec3(0.0, 0.25, 0.0))), 0.0);
      vec3 fill = vec3(0.010, 0.003, 0.022) + vec3(0.035, 0.008, 0.05) * lam;
      vec3 lc = mix(uPink, uBlue, smoothstep(2.5, 11.0, vW.y));
            vec3 col = mix(fill, lc, line * (1.0 - dense));
      col += uHaze * 0.25 * dense;
      col = mix(col, uHaze, fogF * 0.85);
      gl_FragColor = vec4(col, 1.0);
    }`,
});
const terrain = new THREE.Mesh(terrainGeo, terrainMat);
terrain.frustumCulled = false; terrain.name = 'terrain';
scene.add(terrain);

// ---------------------------------------------------------------- camera rig
function camAt(t) {
  const z = camZ(t);
  const sway = 0.25 * Math.sin(t * 0.45);
  const pos = new V3(valleyX(z) + sway, 1.35 + 0.10 * Math.sin(t * 0.8 + 0.4), z);
  const ahead = 36;
  const tgt = new V3(valleyX(z - ahead) + sway * 0.5, pos.y - ahead * Math.tan(THREE.MathUtils.degToRad(3.0)), z - ahead);
  // bank into the curve of the valley
  const curv = valleyX(z - 18) - 2 * valleyX(z - 9) + valleyX(z);
  const roll = clamp(curv * 0.9, -0.08, 0.08) + 0.012 * Math.sin(t * 0.6);
  return { pos, tgt, roll };
}

// ---------------------------------------------------------------- post: bloom, then CA / vignette / scan lines / grain / fades
// Post chain (PROMPT.md): neon + CRT. This list is exactly what gets rendered.
//   neon: a tight core bloom plus a soft halo over the HDR grid lines, Neutral tone mapping (keeps the hue,
//         rolls the hottest cores toward white), a little extra saturation
//   CRT:  stronger radial chromatic aberration, visible scan lines, a deep vignette and grain
const POST = [
  { type: 'bloom', id: 'core', intensity: 1.6, threshold: 1.0, smoothing: 0.15, radius: 0.4, levels: 5 },
  { type: 'bloom', id: 'halo', intensity: 0.5, threshold: 0.8, smoothing: 0.3, radius: 0.9, levels: 8 },
  { type: 'toneMapping', mode: 'NEUTRAL' },
  { type: 'hueSaturation', saturation: 0.25 },
  { type: 'chromaticAberration', offset: 0.0018, radial: true, modulationOffset: 0.25 },
  { type: 'scanline', density: 1.6, opacity: 0.16, scroll: 0.02 },
  { type: 'vignette', offset: 0.22, darkness: 0.8 },
  { type: 'noise', opacity: 0.07 },
];
const post = await createPost(renderer, scene, camera, { width: W, height: H, samples: 4, effects: POST });

// ---------------------------------------------------------------- frame
function renderFrame(t) {
  const c = camAt(t);
  camera.position.copy(c.pos); camera.up.set(0, 1, 0); camera.lookAt(c.tgt); camera.rotateZ(c.roll);
  camera.updateMatrixWorld(true);
  // camera-attached far layers: follow position, keep world orientation
  sky.position.copy(c.pos);
  ridge.position.set(c.pos.x, -14, c.pos.z);
  sunGroup.position.copy(c.pos).addScaledVector(SUN_DIR, SUN_DIST);
  sunGroup.lookAt(c.pos);
  // terrain: snap the mesh offset to the vertex spacing so vertices always sample the same height-field points
  terrainMat.uniforms.uOffZ.value = Math.floor(c.pos.z / DZ) * DZ;
  terrainMat.uniforms.uCamPos.value.copy(c.pos);
  for (const m of [skyMat, sunMat, ridgeMat, terrainMat]) m.uniforms.uTime.value = t;
  post.render(t, { fade: smooth(prog(t, 0.0, 1.2)) * (1 - smooth(prog(t, DURATION - 1.0, DURATION))) });
}
window.renderFrame = renderFrame;
window.__ready = (async () => { renderFrame(0); renderFrame(10); renderer.getContext().finish(); return true; })();
const qp = new URLSearchParams(location.search);
if (qp.has('t')) window.__ready.then(() => renderFrame(parseFloat(qp.get('t'))));
