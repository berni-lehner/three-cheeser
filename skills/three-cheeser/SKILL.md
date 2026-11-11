---
name: "three-cheeser"
description: "Interview the user about a short Three.js motion-graphics explainer (style, camera, timeline beats, post-processing) until a production prompt exists, then write deterministic t-driven code for three-cheeser render."
---

# three-cheeser: Three.js explainer videos from interview to prompt to code

Use this skill when someone wants a short, rendered motion-graphics or explainer video built
in Three.js ("make an explainer about X", "a 15 s animation showing how Y works", "turn this
idea into a Three.js video").

The full workflow has six steps. This skill covers steps 1 to 5; step 6 is the `three-cheeser` Python package:
the command `three-cheeser render <project>` or its notebook `render_threejs_video.ipynb`. The same package can run
steps 1 to 5 with a local model (`three-cheeser create`, notebook `create_video_with_local_llm.ipynb`), with this
skill as the model's instructions.

1. **Rough idea:** the user's starting point, anything from one line to a half-written prompt.
2. **Grill:** interview the user until every section of the production prompt is decided (section 2).
3. **Prompt generation:** write the production prompt in the canonical structure (section 3).
4. **Prompt refinement (optional):** offer critique and variants, and iterate until the user approves (section 4).
5. **Three.js code:** turn the approved prompt into a project folder (`PROMPT.md`, `index.html`,
   `scene.js`, `post.js`, `package.json`, optional `assets/`) that follows the render contract (section 5).
6. **Code to MP4:** the user runs `three-cheeser render <project> [-o OUTPUT]` (or the render notebook). It
   renders exactly what the code defines, post-processing included; nothing about the look is set at render time,
   so every visual decision (the post chain too) is made in steps 2 to 5 and written into the code. Not part of
   this skill.

Always say which step you're on. If the user arrives mid-way (e.g. with a finished prompt), skip
to that step, but still score their material against the checklist in section 1 and ask about
gaps before writing code. Never invent beats, text or data the user would want a say in.
Propose defaults and let them confirm.

---

## 1. Anatomy of a production prompt (what we are converging on)

All good prompts of this kind share these sections, in this order. Every bold item is a decision
the interview must settle.

**A. Header (one paragraph)**
- **Duration, resolution, fps**: default 15 s, 1920×1080, 60 fps.
- "explainer / motion-graphics video in **Three.js**", **title** in quotes, **style keyword**
  (glassmorphism, soft clay, holographic sci-fi, paper cut-out, blueprint, neon...).
- Pipeline sentence, always the same: "Render it frame by frame to MP4 with Playwright and
  ffmpeg, with every animation driven by a time value t so the output is deterministic."

**B. Style / world**
- **Background**: void colour (hex), dome with GLSL gradient or blobs, studio floor, star field.
- **Palette**: base tones plus **one accent hex** (e.g. #ff8a4c, #4f46e5, #ffb547).
- **Material system**, named with concrete Three.js classes and parameters:
  - glass: `MeshPhysicalMaterial` with transmission, roughness ~0.4, rounded extruded slabs
  - clay: `MeshPhysicalMaterial` with sheen, extended via `onBeforeCompile` with rim light + noise dissolve
  - holographic: additive Points, fresnel shells, scan lines
- **Lighting**: env map (RoomEnvironment / baked dome PMREM), hemisphere, key with shadow type
  (VSM, soft), fill.
- **Text system**: either canvas textures on 3D panels (redrawn per frame) or a 2D canvas
  overlay composited **after tone mapping**. Name the fonts (SF Pro headlines, mono labels),
  the furniture (step chips, corner brackets, top rail with timecode) and the label method
  (labels pinned by projecting 3D positions to screen, hidden when occluded/behind).

**C. Hero object(s)** (optional section when one object carries the piece: a globe, an engine, a
city). Geometry recipe, custom shaders, data sources (e.g. world-atlas land-110m via
topojson-client to a land mask, then Fibonacci-sphere points where the mask is land).

**D. Camera language**
- Structure: fly-through between scene positions, keyframed orbit (lat/lon/distance), or easing
  between keyframed positions and look-at targets.
- Motion texture: slow drift inside a scene, fast whip between scenes (expo ease), sideways
  look-at offset so the subject sits beside the text.

**E. Story / timeline**: numbered beats, each with:
- **name** and **time window** (e.g. "Build it (6 to 9.5 s)"); windows must add up to the duration
- **on-screen text**, verbatim in quotes
- **action**: what appears, moves, transforms
- **technique** where it matters: InstancedMesh, Bezier arcs, slerp great circles, TubeGeometry
  with a flowing-dash shader, analytic confetti under gravity, typing on a canvas texture...
- the last beat is a **reveal/close**: wide shot, scrim, closing line, pill or badge

**F. Throughout** (connective tissue): a tube drawing on along a CatmullRom curve, parallax
decor (glass spheres, rings, orbs), and rules like "keep them away from the camera path".

**G. Finish: the post chain** (built by `post.js` from an effect list; see section 5, "Post-processing")
- half-float HDR render target with 4× MSAA
- **glow / neon**: `bloom` (mipmap) with an explicit threshold intent ("only HDR > 1 glows", "only
  dissolve edges glow"), or `selectiveBloom` on named objects; realistic neon = a tight `core` bloom plus a
  soft `halo` bloom over emissive tubes driven to HDR (2 to 8×) with whitened cores
- **colour**: `toneMapping` (Neutral for light/premium and neon, ACES for filmic sci-fi, AgX for soft;
  none = clip, keeps neon saturated), optional `exposure`, `lut` (.cube grade), `hueSaturation`,
  `brightnessContrast`, `sepia`
- **film / CRT**: `noise` (grain), `vignette`, `chromaticAberration`, `scanline`, `pixelation`,
  `glitch` (deterministic, in time windows)
- every effect: `opacity` and `blend`; numbers, not adjectives ("noise opacity 0.06, overlay blend")
- numeric safety: "clamp any value that goes into pow() so it can't produce NaN"

**H. QA line**: "Keep all text inside the frame, readable and away from the 3D objects, and
check still frames from every scene before rendering the full clip."

### The three reference prompts, reduced to their skeletons

| | Glass ("From idea to app") | Clay ("How RAG works") | Holo ("How the internet sends a message") |
|---|---|---|---|
| World | dark space, dome with violet/orange/blue/pink blobs | off-white studio, gradient dome, ShadowMaterial floor with dotted grid | navy void #01040b, star Points |
| Material | frosted MeshPhysical glass slabs, canvas faces | clay MeshPhysical + sheen + rim + noise dissolve, indigo edges | glowing dot globe, ocean fresnel, atmosphere shell |
| Text | canvas textures on panels, big "STEP 0X" labels | 2D overlay after tone mapping, step chips, mono labels | 2D overlay, corner brackets, mono rail + timecode, glowing headlines |
| Camera | fly-through, drift + expo whips | keyframed positions + look-at, drift, orbit for depth | orbit by lat/lon/distance + sideways look-at shift |
| Beats | Describe, Plan, Build, Ship, Reveal | Intro, Embed, Search, Generate, Close | Title, Split, Route, Reassemble, Close |
| Connective | glowing tube + glass decor off the camera path | Bezier tubes with flowing dashes | great-circle tubes, router rings, router log |
| Post | MSAA HDR, subtle bloom, Neutral, CA/vignette/grain | MSAA HDR, very high bloom threshold, Neutral, grain/vignette/CA | MSAA HDR, bloom, ACES, scan lines, rolling band, grain, vignette, CA |

Use the table to offer **presets** in the interview ("glass like the app explainer, clay like
the RAG one, holo like the network one, or something new?").

---

## 2. Step 2: the grilling playbook

Ask with the multiple-choice question tool when available (max 4 questions per call, the
recommended option first, "Other" is always possible). Otherwise ask in plain text, numbered.
Ask in rounds. After each round, briefly restate what is now decided, then ask the next
round. Typically 4 to 6 rounds.

**Round 1: subject and frame**
- What is the video explaining, and who watches it? (This drives the beats.)
- Title (offer 2 or 3 phrasings).
- Duration / resolution / fps (default 15 s, 1080p, 60 fps; mention 30 fps halves render time).
- Style direction: glass / clay / holographic / other (describe).

**Round 2: look**
- Background and palette: propose 2 palettes as hex lists for the chosen style, plus the one accent.
- Material recipe: confirm the preset recipe or adjust (roughness, transmission, sheen, dissolve).
- Lighting and shadows (light styles: soft VSM key; dark styles: emissive + env only).
- Text system: on-panel canvas textures vs 2D overlay; fonts; furniture (chips, brackets,
  rail, timecode); headline colour/glow.

**Round 3: hero, camera, connective tissue**
- Is there a hero object? Does it need real data (maps, routes, numbers)? If yes, which source
  and whether it can be bundled locally (the render browser may be offline).
- Camera structure (fly-through / orbit / keyframes) and motion texture (drift, whip ease,
  sideways offset for text).
- Connective element running through the piece, decor/parallax, keep-out rules.

**Round 4: the timeline (the most important round)**
- Propose a **draft beat sheet** yourself: 4 to 6 beats with time windows, verbatim on-screen
  text, action and technique. Show it as a numbered list and ask the user to
  accept/edit/replace each beat. Grill on:
  - exact text strings (typos here end up in the video)
  - what transforms into what (cards → points → snippets; message → chunks → packets)
  - timing pressure: does each beat have at least ~2 s? Is there a 0.3 to 0.6 s transition?
  - payoff: what is the "aha" visual in each beat?
  - the closing line and the final hold (at least 1 s of readable end card)

**Round 5: post-processing** (the effect families from section 5, "Post-processing")
- Start from a preset as the multiple-choice options: the style's own chain (recommended, from the
  reference table), `neon`, `film`, `crt`, `glitch`, or none (flat, like slides).
- **Glow / neon:** which elements glow (everything above a brightness threshold, or only named objects
  via `selectiveBloom`)? Soft bloom or realistic neon (core + halo, hot white cores)?
- **Colour:** tone mapping (Neutral / ACES / AgX / none), a colour grade (LUT file the user supplies, or
  hue/saturation, contrast), sepia or not.
- **Film / CRT:** grain amount, vignette, chromatic aberration strength, scan lines, pixelation, glitch
  bursts (which time windows, e.g. on scene cuts).
- Text must stay exact: the overlay and text panels are drawn after grading, CA and vignette, so only
  the grain lies on top. Confirm that, or ask whether the text should glitch too.
- Write the decisions as numbers in the prompt and as the `POST` list in scene.js. The renderer has no
  post-processing settings: what scene.js defines is what gets rendered. If the user can't decide between
  chains, render comparison stills of 2 or 3 candidates in step 5 (see "Comparing candidate chains") and let
  them pick before handing over.

**Round 6: finish and QA**
- Anything that must not appear (brands, real people, copyrighted marks); keep it generic.
- Output preference: render target machine (GPU or not); 4 s/frame in software WebGL means
  ~1 h for 900 frames.

**Exit criterion:** every bold item in section 1 has a decided value and the beat windows cover
the full duration. Then write the prompt.

---

## 3. Step 3: generate the production prompt

Write it as prose in the canonical order A to H, dense like the reference prompts: concrete class
names, hex colours, time windows, verbatim strings in quotes, explicit techniques. Template:

```
Make a {D}-second, {W}×{H}, {FPS}fps {explainer|motion-graphics} video in Three.js titled
"{TITLE}", in a {STYLE} style. Render it frame by frame to MP4 with Playwright and ffmpeg,
with every animation driven by a time value t so the output is deterministic.

Style: {world}. {palette with hexes}, accent {#hex}. {material recipe}. {lighting}.
{text system: fonts, furniture, label pinning}.

{Hero section, if any.}

{Camera language.}

1. {Beat} ({t0}–{t1}s): {action, verbatim "text", technique}.
2. ...
N. {Close} ({t0}–{D}s): {wide shot, closing "line"}.

Throughout: {connective tissue and keep-out rules}.

Finish with a half-float HDR render target with 4× MSAA and a post.js chain: {glow: bloom/selectiveBloom with
threshold intent and numbers}, {colour: tone mapping, grade}, {film/CRT: grain, vignette, CA, scan lines,
glitch windows}, with the text overlay drawn after grading. Clamp any shader value that goes into pow() so it can't produce NaN.
Keep all text readable, inside the frame and away from the 3D objects, and check still frames
from every scene before rendering the full clip.
```

Show the full prompt in a code block so it is easy to copy, then offer step 4: "Approve as is, or
refine it?"

---

## 4. Step 4: refine the prompt (optional)

Run this step when the user asks for it, or when your own review finds problems. Each pass does one
or more of the following, then shows the revised prompt with the changes summarised in one or two
lines:

- **Critique against the checklist.** List missing or vague items: an unnamed technique, a beat
  without a time window, text not quoted verbatim, a missing bloom intent or QA line.
- **Feasibility review.** Flag anything risky for a deterministic headless render: network data at
  render time, physics engines with internal state, more than ~5 transmissive objects in view,
  >200k particles, beats shorter than ~1.5 s, more than ~12 words of body text on screen at once.
  Suggest the cheaper equivalent.
- **Timing pass.** Print the beat windows as a table (start, end, length, text) and check that they
  are contiguous, cover the full duration, and leave a readable hold at the end.
- **Variants.** On request, offer 2 or 3 alternative beat sheets or style treatments side by side
  (e.g. calmer vs punchier, a different hero metaphor) and let the user mix and match.
- **Tightening.** Rewrite for density in the reference style: concrete class names, hex values,
  verbatim strings, explicit easings.

Repeat until the user says it's approved. Then save the final prompt as `PROMPT.md` in the
project folder: it's the spec the code is checked against.

---

## 5. Step 5: write the code (render contract)

Create a project folder named after the title (kebab-case):

```
<project>/
  PROMPT.md        approved production prompt
  index.html       import map + <script type="module" src="./scene.js">
  scene.js         the whole piece, including its default post chain (const POST = [...])
  post.js          copied verbatim from the appendix of this skill (pmndrs postprocessing wrapper)
  package.json     {"dependencies": {"three": "0.186.1", "postprocessing": "6.39.6"}} (+ e.g. world-atlas, topojson-client)
  assets/          local data/fonts if any (never fetch from the network at render time)
```

### The contract (`three-cheeser render` and the notebooks rely on it)
1. `window.__meta = { title, width, height, fps, duration }` is set synchronously at the top.
2. `window.__ready` is a Promise that resolves once fonts are loaded (`document.fonts.load(...)`),
   data assets are fetched, shaders are compiled and one frame has been rendered.
3. `window.renderFrame(t)` renders the frame at time `t` (seconds) **synchronously**, and is a
   **pure function of t**: no `Math.random()`, `Date`, `performance.now()`, `requestAnimationFrame`
   or accumulated state. Use a seeded PRNG (mulberry32) at build time; closed-form motion
   (e.g. ballistic confetti `p0 + v·e + g/k·(τ − e)`); caches keyed on clamped t are fine.
4. The canvas is exactly `width×height` at `devicePixelRatio = 1`; the renderer uses
   `preserveDrawingBuffer: true`.
5. The import map points at `./node_modules/...` (the renderer runs `npm install`). Data files
   are read from `./node_modules/<pkg>/...` or `./assets/...` with relative URLs.
6. Optional: `?t=5.2` in the URL renders that frame on load, for quick previews.
7. Post-processing goes through `post.js`: scene.js passes its chain to `createPost(..., { effects: POST })`
   and calls `post.render(t, { fade })` at the end of `renderFrame`. The chain in scene.js is final: nothing
   outside the code changes it. `post.js` publishes `window.__postResolved` (the notebook prints it).
   Never build an EffectComposer by hand next to it.

### Index.html

```html
<!doctype html><html><head><meta charset="utf-8"><title>TITLE</title>
<style>html,body{margin:0;background:#000;overflow:hidden}canvas{display:block}</style>
<script type="importmap">{"imports":{"three":"./node_modules/three/build/three.module.js",
"three/addons/":"./node_modules/three/examples/jsm/",
"postprocessing":"./node_modules/postprocessing/build/index.js"}}</script></head>
<body><script type="module" src="./scene.js"></script></body></html>
```

### Scene.js skeleton (start from this, then build the beats)

```js
import * as THREE from 'three';
import { createPost } from './post.js';     // copy post.js verbatim from the appendix

const META = { title: 'TITLE', width: 1920, height: 1080, fps: 60, duration: 15 };
window.__meta = META;
const { width: W, height: H, duration: DURATION } = META;
const ACCENT = '#ff8a4c';
const SANS = '"SF Pro Display", Inter, "Helvetica Neue", sans-serif';
const MONO = '"SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace';

// ---- helpers (pure)
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, p) => a + (b - a) * p;
const prog = (t, a, b) => clamp((t - a) / (b - a));          // 0..1 progress of a window
const easeOutCubic = p => 1 - Math.pow(1 - p, 3);
const easeInOutCubic = p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
const easeInOutExpo = p => p <= 0 ? 0 : p >= 1 ? 1 : p < .5 ? Math.pow(2, 20 * p - 10) / 2 : (2 - Math.pow(2, -20 * p + 10)) / 2;
const easeOutBack = p => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(p - 1, 3) + c1 * Math.pow(p - 1, 2); };
function mulberry32(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const rnd = mulberry32(1234);

// ---- renderer / scene / camera
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H);
// tone mapping is an effect in the post chain (post.js sets renderer.toneMapping = NoToneMapping)
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(40, W / H, 0.1, 2000);
scene.add(camera);                                    // so camera-fixed children render

// ---- beats register updaters: each is (t) => void and must be pure in t
const updaters = [];

// ---- camera: keyframes (spherical around a target) + drift
const KEYS = [ { t: 0, tgt: [0, 0, 0], az: 0, el: 10, r: 10 }, /* ... */ { t: DURATION, tgt: [0, 0, 0], az: 20, el: 12, r: 14 } ];
function camAt(t) {
  let i = 0; while (i < KEYS.length - 2 && t > KEYS[i + 1].t) i++;
  const A = KEYS[i], B = KEYS[i + 1], p = easeInOutCubic(prog(t, A.t, B.t));
  const tgt = new THREE.Vector3(...A.tgt).lerp(new THREE.Vector3(...B.tgt), p);
  const az = THREE.MathUtils.degToRad(lerp(A.az, B.az, p)), el = THREE.MathUtils.degToRad(lerp(A.el, B.el, p)), r = lerp(A.r, B.r, p);
  const pos = tgt.clone().add(new THREE.Vector3(Math.sin(az) * Math.cos(el) * r, Math.sin(el) * r, Math.cos(az) * Math.cos(el) * r));
  pos.x += 0.06 * Math.sin(t * 0.7); pos.y += 0.04 * Math.sin(t * 0.9 + 1);   // drift
  return { pos, tgt };
}

// ---- 2D overlay drawn every frame, composited after tone mapping
const ov = document.createElement('canvas'); ov.width = W; ov.height = H;
const oc = ov.getContext('2d');
const ovTex = new THREE.CanvasTexture(ov); ovTex.colorSpace = THREE.SRGBColorSpace; ovTex.minFilter = THREE.LinearFilter; ovTex.generateMipmaps = false;
const toScreen = p => { const v = p.clone().project(camera); return { x: (v.x + 1) / 2 * W, y: (1 - v.y) / 2 * H, behind: v.z > 1 }; };
function drawOverlay(t) { oc.setTransform(1, 0, 0, 1, 0, 0); oc.clearRect(0, 0, W, H); /* headlines, chips, labels */ ovTex.needsUpdate = true; }

// ---- post chain, from the prompt: exactly what gets rendered
const POST = [
  { type: 'bloom', intensity: 0.8, threshold: 1.0, radius: 0.7 },            // threshold above lit-surface luminance
  { type: 'toneMapping', mode: 'NEUTRAL' },                                  // or 'ACES_FILMIC', 'AGX'; omit = clip
  { type: 'chromaticAberration', offset: 0.0008 },
  { type: 'vignette', offset: 0.3, darkness: 0.5 },
  { type: 'noise', opacity: 0.05 },
];
const post = await createPost(renderer, scene, camera, { width: W, height: H, samples: 4, effects: POST, overlay: ovTex });

// ---- frame
function renderFrame(t) {
  for (const u of updaters) u(t);
  const c = camAt(t); camera.position.copy(c.pos); camera.lookAt(c.tgt); camera.updateMatrixWorld(true);
  drawOverlay(t);
  post.render(t, { fade: 1 });          // fade: 0..1 multiplier at the very end (fade from / to black)
}
window.renderFrame = renderFrame;
window.__ready = (async () => {
  await Promise.all([`500 40px ${SANS}`, `700 40px ${SANS}`, `500 40px ${MONO}`].map(f => document.fonts.load(f).catch(() => null)));
  renderFrame(0); renderer.getContext().finish(); return true;
})();
const qp = new URLSearchParams(location.search);
if (qp.has('t')) window.__ready.then(() => renderFrame(parseFloat(qp.get('t'))));
```

### Add-ons for 3D text panels and layout (use when the text lives on panels in the scene)

```js
// 1) Panels drawn AFTER tone mapping: a second scene rendered on top of the graded image.
//    ACES/Neutral would otherwise grey and tint white text; only the grain lies on top of the panels.
const panelScene = new THREE.Scene();
// ... panel meshes: MeshBasicMaterial({ map: canvasTex, transparent: true, depthTest: false, depthWrite: false })
//     with canvasTex.colorSpace = THREE.SRGBColorSpace (colours come out exactly as drawn on the canvas)
// pass it to post.js, which draws it after grading, distortion and vignette, before the grain:
const post = await createPost(renderer, scene, camera, { width: W, height: H, effects: POST, overlay: ovTex, panels: panelScene });

// 2) Place things by screen pixel: world point at pixel (px, py), depth d, for the camera at time tRef.
const TANH = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
function screenAnchor(tRef, px, py, d) {
  const { pos, tgt } = camAt(tRef);
  const f = tgt.clone().sub(pos).normalize(), r = f.clone().cross(new THREE.Vector3(0, 1, 0)).normalize(), u = r.clone().cross(f);
  const k = (2 * TANH * d) / H;
  return pos.clone().addScaledVector(f, d).addScaledVector(r, (px - W / 2) * k).addScaledVector(u, (H / 2 - py) * k);
}
// world panel scale from its pixel size at that depth: mesh.scale.set(pxW * k, pxH * k, 1); billboard each frame:
// mesh.quaternion.copy(camera.quaternion). Camera-fixed HUD panels: recompute the anchor every frame with tRef = t.

// 3) Layout probe: where do key points land on screen at time t? Call it from Playwright before placing panels.
window.__project = (t, pts) => {
  const c = camAt(t), cam = camera.clone(); cam.position.copy(c.pos); cam.lookAt(c.tgt); cam.updateMatrixWorld(true);
  return pts.map(p => { const v = new THREE.Vector3(...p).project(cam); return [Math.round((v.x + 1) / 2 * W), Math.round((1 - v.y) / 2 * H)]; });
};
```

Layout workflow: after the camera keyframes are drafted, call `__project` for the hero's key points (head,
centre, extremities, target panels) at the middle of every beat. Then put captions and data panels in
the empty screen regions with `screenAnchor`, *before* the first full stills pass. That turns layout from
guesswork into numbers. In Python: `page.evaluate("window.__project(6.0, [[x,y,z], ...])")`.

### Building the beats
- One block per beat: build objects once, then push an updater that maps `t` to state with
  `prog(t, t0, t1)` and easings. Hide objects (`visible = false`) before their entrance and keep
  them in their final state afterwards, unless the beat says they leave.
- Canvas-texture panels: redraw only when `round(clamp(t, a, b) * 240)` changes, then
  `tex.needsUpdate = true`. Draw in pixel units (`ppu` pixels per world unit, ~200), not
  in a scaled context with tiny fonts.
- Typing: `n = floor(prog(t, a, b) * text.length)`; cursor blinks with `floor(t / 0.27) % 2`.
- Draw-on tubes: TubeGeometry + `setDrawRange(0, floor(frac * tubularSegments) * radialSegments * 6)`,
  or a shader that discards `vUv.x > uProg`. Use `getPointAt` (arc-length) for the head.
- Projected labels: `toScreen(worldPos)`; skip when `behind`; for globes also hide when
  `dot(normal, toCamera) < 0`.
- Decor keep-out: sample `camAt(t)` every 0.04 s; reject decor within ~4.5 units of any
  camera position or ~2.5 units of any camera-to-target segment, and inside content volumes.

### Hard-won pitfalls (check these before the first stills)
- Post-processing goes through `post.js` only. If a scene needs a custom full-screen effect, add it to
  `CATALOG` in post.js as an `Effect` with a stage number, and make it a pure function of t (a `setTime(t)`
  method); never use the library's `GlitchEffect` (Math.random) or adaptive tone mapping (accumulated state).
  For the old three.js `ShaderPass`: it deep-clones its uniforms, so assign live textures after construction.
- Bloom threshold works on HDR luminance: directly lit off-white surfaces can exceed 1.5. Put
  the threshold above them and make the intended glow (dissolve edges, heads, orbs) brighter (5 to 25×).
- Transmissive glass only refracts **opaque** objects; other glass and transparent planes are
  invisible through it. Put glowing lines behind glass on purpose (it reads as frosted).
- Neighbouring scenes show up in the background. Space them so they fall outside the FOV:
  horizontal half-FOV `atan(tan(fov/2)·aspect)`, roughly ±33° at fov 40, 16:9. A snake or grid
  layout keeps the wide reveal compact and leaves a gap in the middle for the end-card text.
- Text and the camera's sideways drift can push labels off-frame; keep about 6% safe margins and test the
  extreme drift positions.
- Dissolve shaders: patch the shadow depth material too (`customDepthMaterial`) so shadows
  dissolve with the object.
- Clamp everything that goes into `pow()`; `pow(negative, x)` is NaN, and NaN gets smeared by bloom.
- Confetti or particles in front of text hurt readability: launch them behind the glass/card,
  or sideways.
- **Additive point clouds: match density across parts.** With additive blending, brightness grows with
  points per screen pixel, so a small part with too many samples (a head, a brain) blows out into a
  white blob. Size each part's sample count by its surface area, roughly `n ≈ area × points-per-unit²`,
  and keep inner structures (the brain inside the head) dimmer.
- **World-space panels leak into other shots.** A panel placed for one beat sits at a frame edge during
  close-ups and transitions. Show world panels only in the beats (or wide shots) they belong to, and fade
  them out before the camera moves. Streams and tubes can fly to off-screen targets in close-ups; the
  target only has to be visible when the camera is wide.
- **Thin planes go edge-on.** A scan plane, card or ring seen side-on vanishes. Check its normal against
  the camera direction in that beat and tilt it (e.g. an oblique slice) so it reads.
- **Text panels and tone mapping.** ACES desaturates and dims whites and Neutral greys them. Give text
  panels to post.js as `panels` (and the 2D canvas as `overlay`), both with `colorSpace = SRGBColorSpace`, so
  they are drawn after grading and white stays exactly white.
- **Neon that looks like neon.** Drive tube/line colours to HDR (2 to 8× the base colour, `toneMapped: false`
  on custom materials), whiten the core (mix toward white by the fresnel or the distance to the line centre),
  keep the surroundings below 1, then bloom with threshold about 1: a tight `core` bloom (radius 0.4, levels 5)
  plus a soft `halo` bloom (radius 0.9). Neutral tone mapping keeps the hue; AgX and ACES grey neon.
- **Name the objects post-processing may select** (`mesh.name = 'sun'` or `mesh.userData.postTags = ['glow']`),
  so `selectiveBloom` can find them.
- Headless software WebGL (SwiftShader) is ~3 to 5 s per 1080p frame. Size `samples`, shadow map
  and bloom accordingly, and tell the user the expected render time.

### QA before handing over
If Python + Playwright are available, first run the `__project` layout probe (above), then render stills
at the midpoint of every beat, at each transition (where panels leak and planes go edge-on) and at
the final hold. Look at every one of them; fix overlaps, off-frame text, washed-out exposure,
blown-out point clouds, unwanted neighbours and empty frames, then repeat. With the package installed:
`three-cheeser stills <project> --times 1,4.5,8,11.5,14.5` (writes `<project>/render/stills/`). Without it,
a minimal still renderer:

```python
import functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
root = Path("PROJECT_DIR").resolve()
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    pg = b.new_page(viewport={"width": 1920, "height": 1080}); pg.set_default_timeout(300_000)
    pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/index.html"); pg.wait_for_function("window.__ready !== undefined"); pg.evaluate("window.__ready")
    (root / "stills").mkdir(exist_ok=True)
    for t in [1.0, 4.5, 8.0, 11.5, 14.5]:
        pg.evaluate(f"window.renderFrame({t})"); pg.screenshot(path=str(root / "stills" / f"t_{t:05.2f}.png"))
    b.close()
```

Deliver the project folder as a zip, plus a short note covering the beat windows, anything that
deviates from the prompt (e.g. font fallbacks) and the expected render time. Finish by handing off
to step 6: "Unzip it into `threejs-videos/` of your three-cheeser folder and run
`three-cheeser render threejs-videos/<project>` (add `--gpu` on a desktop with a graphics card; `-o <folder>`
for another output folder). Or set `PROJECT_DIR` in the config cell of `render_threejs_video.ipynb` and run its
cells. It renders what the code defines; after any code change it re-renders the stale frames by itself."
Both use the package's `ThreejsRender` class, which reads size, fps and duration from `window.__meta`, so keep
those in sync with the prompt.

---

## Post-processing with post.js (glow / neon, film / CRT, colour)

`post.js` (appendix) wraps pmndrs `postprocessing` 6.39.6, the engine under react-postprocessing, for three r186.
It runs in the browser, in the same WebGL frame as the scene, so scene-aware effects (selective bloom on named
objects) work. A chain is a list of effects; order does not matter, because post.js sorts them by stage and
packs them into as few passes as the library allows (one convolution or UV effect per pass).

| Family | Effect | Main parameters (defaults) |
|---|---|---|
| glow | `bloom` | intensity 1, threshold 0.9, smoothing 0.03, radius 0.85, levels 8 |
| glow | `selectiveBloom` | as bloom + `select: [names or postTags]`, ignoreBackground true |
| colour | `exposure` | exposure 1 (before tone mapping) |
| colour | `toneMapping` | mode: ACES_FILMIC, AGX, NEUTRAL, REINHARD, REINHARD2, CINEON, UNCHARTED2, LINEAR |
| colour | `lut` | file: "assets/x.cube" (local file, loaded before `__ready`) |
| colour | `hueSaturation`, `brightnessContrast`, `sepia` | hue / saturation, brightness / contrast (−1..1), intensity |
| film | `pixelation` | granularity 6 |
| film | `glitch` | strength 0.5, rate 10, slices 14, rgbShift 0.006, windows [[t0, t1], …] (empty = always) |
| film | `chromaticAberration` | offset 0.0012 (or [x, y]), radial true, modulationOffset 0.2 |
| film | `scanline` | density 1.25, scroll 0, opacity 0.08, blend overlay |
| film | `vignette` | offset 0.35, darkness 0.55 |
| film | `noise` | opacity 0.06, blend overlay (grain re-seeded from t) |

Every effect also takes `opacity`, `blend` and an optional `id` (two blooms: `core` and `halo`).
Stage order: glow → exposure / tone mapping → colour → distortion (pixelation, glitch, CA) → scan lines /
vignette → 3D text panels → 2D overlay → grain → fade.

Recipes (`PRESETS` in post.js; offer them in the interview, then write the chosen chain out effect by effect in
scene.js): `neon` (core + halo bloom, Neutral, saturation +0.25, light CA, vignette, grain); `film` (soft bloom,
exposure 1.3, ACES, contrast, CA, strong vignette, grain 0.10); `crt` (bloom, Neutral, stronger CA, scan lines,
deep vignette, grain); `glitch` (bloom, AgX, glitch bursts, CA, scan lines, grain). Recipes combine: "neon + CRT"
= the neon blooms, tone mapping and saturation, plus the CRT chromatic aberration (0.0018), scan lines (density
1.6, opacity 0.16, scroll 0.02), vignette (offset 0.22, darkness 0.8) and grain (0.07). Where both define an
effect, take one value, never two copies of the same effect type (except deliberate `core` / `halo` blooms).

Comparing candidate chains (step 5 QA, only when the user is undecided): copy the project folder once per
candidate, write each candidate's `POST` into its copy, render the same 2 or 3 stills from each with the still
renderer below, and show them side by side with labels. Keep the chosen chain in the real scene.js and delete
the copies. The notebook never chooses: it renders the code.

Determinism rules post.js already follows (keep them when extending it): `composer.render(0)`, shader `time`
set to t on every pass, custom effects get `setTime(t)`, no `Math.random`, no adaptive tone mapping, and no input
from outside the code (no URL or window settings change the chain).

## Appendix: post.js (copy verbatim into every project)

```js
// post.js: declarative, deterministic post-processing for t-driven Three.js videos.
// Built on pmndrs "postprocessing" (the engine under react-postprocessing). Copy this file into the project
// unchanged; the chain itself is defined in scene.js (const POST = [...]) and is exactly what gets rendered.
//
//   import { createPost } from './post.js';
//   const post = await createPost(renderer, scene, camera, { width: W, height: H, effects: POST, overlay: ovTex });
//   (optional: panels: panelScene, a second scene of 3D text panels drawn after grading, like the overlay)
//   function renderFrame(t) { ...; post.render(t, { fade }); }
//
// An effect is { type, id?, ...params }. Order does not matter: effects are sorted into a fixed, physically sensible
// stage order (glow -> exposure/tone -> colour -> distortion -> scan lines/vignette -> text overlay -> grain -> fade) and packed into as
// few EffectPasses as the library allows (one convolution or UV effect per pass). Every effect also takes
// `opacity` (0..1) and `blend` ('normal' | 'add' | 'screen' | 'overlay' | 'softLight' | 'multiply' | ...).
// Determinism: the shader time is set to t (never accumulated), composer.render() always gets delta 0, and the
// library's GlitchEffect (Math.random) is replaced by a glitch that is a pure function of t.

import * as THREE from 'three';
import {
  EffectComposer, RenderPass, EffectPass, Effect, EffectAttribute, BlendFunction,
  BloomEffect, SelectiveBloomEffect, ToneMappingEffect, ToneMappingMode, LUT3DEffect, LUTCubeLoader,
  HueSaturationEffect, BrightnessContrastEffect, SepiaEffect, PixelationEffect, ChromaticAberrationEffect,
  ScanlineEffect, VignetteEffect, NoiseEffect,
} from 'postprocessing';

const BLEND = {
  normal: BlendFunction.NORMAL, add: BlendFunction.ADD, screen: BlendFunction.SCREEN, overlay: BlendFunction.OVERLAY,
  softLight: BlendFunction.SOFT_LIGHT, multiply: BlendFunction.MULTIPLY, lighten: BlendFunction.LIGHTEN,
  darken: BlendFunction.DARKEN, colorDodge: BlendFunction.COLOR_DODGE, alpha: BlendFunction.ALPHA,
};

// ---------------------------------------------------------------- deterministic custom effects
class ExposureEffect extends Effect {
  constructor({ exposure = 1 } = {}) {
    super('ExposureEffect', `uniform float exposure;
      void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor){ outputColor = vec4(inputColor.rgb * exposure, inputColor.a); }`,
    { uniforms: new Map([['exposure', new THREE.Uniform(exposure)]]) });
  }
}
class OverlayEffect extends Effect {          // 2D text canvas (CanvasTexture, colorSpace = SRGBColorSpace)
  constructor(texture) {
    super('OverlayEffect', `uniform sampler2D tOver;
      void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor){
        vec4 o = texture2D(tOver, uv); outputColor = vec4(mix(inputColor.rgb, o.rgb, o.a), inputColor.a); }`,
    { uniforms: new Map([['tOver', new THREE.Uniform(texture)]]) });
  }
}
class FadeEffect extends Effect {             // final multiply: post.render(t, { fade }) fades to black
  constructor() {
    super('FadeEffect', `uniform float fade;
      void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor){ outputColor = vec4(inputColor.rgb * fade, inputColor.a); }`,
    { uniforms: new Map([['fade', new THREE.Uniform(1)]]) });
  }
}
class GlitchTEffect extends Effect {          // horizontal slice tears + RGB split, a pure function of t
  constructor({ strength = 0.5, rate = 10, slices = 14, rgbShift = 0.006, windows = [] } = {}) {
    super('GlitchTEffect', `uniform float uT, strength, rate, slices, rgbShift, active;
      float h11(float p){ p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
      void mainImage(const in vec4 inputColor, const in vec2 uv, out vec4 outputColor){
        float k = floor(uT * rate);
        float burst = step(1.0 - 0.55 * strength, h11(k * 1.7 + 3.1)) * active;   // not every tick glitches
        float row = floor(uv.y * slices * (1.0 + 3.0 * h11(k + 9.2)));
        float tear = (h11(row * 7.3 + k * 1.9) - 0.5) * step(0.75, h11(row + k * 3.7)) * 0.05 * strength * burst;
        vec2 u = vec2(fract(uv.x + tear), uv.y);
        float s = rgbShift * strength * (0.25 + burst * 1.2);
        outputColor = vec4(texture2D(inputBuffer, u + vec2(s, 0.0)).r, texture2D(inputBuffer, u).g,
                           texture2D(inputBuffer, u - vec2(s, 0.0)).b, inputColor.a);
      }`,
    { attributes: EffectAttribute.CONVOLUTION, uniforms: new Map([
      ['uT', new THREE.Uniform(0)], ['strength', new THREE.Uniform(strength)], ['rate', new THREE.Uniform(rate)],
      ['slices', new THREE.Uniform(slices)], ['rgbShift', new THREE.Uniform(rgbShift)], ['active', new THREE.Uniform(1)]]) });
    this.windows = windows;
  }
  setTime(t) {
    const on = !this.windows.length || this.windows.some(([a, b]) => t >= a && t < b);
    this.uniforms.get('uT').value = t; this.uniforms.get('active').value = on ? 1 : 0;
  }
}

// ---------------------------------------------------------------- catalogue: type -> stage, defaults, factory
// Stage order decides where an effect runs in the chain. Defaults are what an effect gets when a param is omitted.
const v2 = o => (Array.isArray(o) ? new THREE.Vector2(o[0], o[1]) : new THREE.Vector2(o, o * 0.5));
export const CATALOG = {
  bloom: { stage: 10, family: 'glow', doc: 'Mipmap bloom on everything brighter than threshold (HDR > 1 = neon only).',
    defaults: { intensity: 1.0, threshold: 0.9, smoothing: 0.03, radius: 0.85, levels: 8 },
    make: p => new BloomEffect({ mipmapBlur: true, intensity: p.intensity, luminanceThreshold: p.threshold,
      luminanceSmoothing: p.smoothing, radius: p.radius, levels: p.levels }) },
  selectiveBloom: { stage: 11, family: 'glow', doc: 'Bloom only on named objects (object.name or userData.postTags).',
    defaults: { intensity: 1.5, threshold: 0.2, smoothing: 0.05, radius: 0.85, levels: 8, select: [], ignoreBackground: true },
    make: (p, ctx) => {
      const e = new SelectiveBloomEffect(ctx.scene, ctx.camera, { mipmapBlur: true, intensity: p.intensity,
        luminanceThreshold: p.threshold, luminanceSmoothing: p.smoothing, radius: p.radius, levels: p.levels });
      e.ignoreBackground = p.ignoreBackground;
      const want = new Set(p.select);
      ctx.scene.traverse(o => { if (o.isMesh || o.isPoints || o.isLine) {
        if (want.has(o.name) || (o.userData.postTags || []).some(tag => want.has(tag))) e.selection.add(o); } });
      if (!e.selection.size) console.warn(`selectiveBloom: no object matches ${JSON.stringify(p.select)}`);
      return e;
    } },
  exposure: { stage: 20, family: 'colour', doc: 'Multiplies the HDR image before tone mapping.',
    defaults: { exposure: 1.0 }, make: p => new ExposureEffect(p) },
  toneMapping: { stage: 21, family: 'colour', doc: "HDR -> display. mode: 'ACES_FILMIC' | 'AGX' | 'NEUTRAL' | 'REINHARD' | 'REINHARD2' | 'CINEON' | 'UNCHARTED2' | 'LINEAR'.",
    defaults: { mode: 'ACES_FILMIC' },
    make: p => {
      if (!(p.mode in ToneMappingMode) || /ADAPTIVE/.test(p.mode)) throw new Error(`toneMapping: unsupported mode ${p.mode}`);
      return new ToneMappingEffect({ mode: ToneMappingMode[p.mode] });
    } },
  lut: { stage: 30, family: 'colour', doc: 'Colour grade from a .cube LUT file (path relative to index.html, e.g. assets/teal-orange.cube).',
    defaults: { file: null }, async: true,
    make: async p => {
      if (!p.file) throw new Error('lut: set file');
      const lut = await new LUTCubeLoader().loadAsync(p.file);
      return new LUT3DEffect(lut, { tetrahedralInterpolation: true });
    } },
  hueSaturation: { stage: 31, family: 'colour', doc: 'hue in radians, saturation -1..1.',
    defaults: { hue: 0, saturation: 0 }, make: p => new HueSaturationEffect({ hue: p.hue, saturation: p.saturation }) },
  brightnessContrast: { stage: 32, family: 'colour', doc: 'brightness and contrast, -1..1.',
    defaults: { brightness: 0, contrast: 0 }, make: p => new BrightnessContrastEffect({ brightness: p.brightness, contrast: p.contrast }) },
  sepia: { stage: 33, family: 'colour', doc: 'Sepia tint; use opacity for strength.',
    defaults: { intensity: 1.0 }, make: p => new SepiaEffect({ intensity: p.intensity }) },
  pixelation: { stage: 50, family: 'film', doc: 'Pixel blocks, granularity in pixels.',
    defaults: { granularity: 6 }, make: p => new PixelationEffect(p.granularity) },
  glitch: { stage: 51, family: 'film', doc: 'Deterministic slice tears + RGB split. windows: [[t0, t1], ...] when active ([] = always).',
    defaults: { strength: 0.5, rate: 10, slices: 14, rgbShift: 0.006, windows: [] }, make: p => new GlitchTEffect(p) },
  chromaticAberration: { stage: 52, family: 'film', doc: 'RGB split; offset as number or [x, y] in UV units; radial = stronger toward the edges.',
    defaults: { offset: 0.0012, radial: true, modulationOffset: 0.2 },
    make: p => new ChromaticAberrationEffect({ offset: v2(p.offset), radialModulation: p.radial, modulationOffset: p.modulationOffset }) },
  scanline: { stage: 60, family: 'film', doc: 'CRT scan lines; density relative to the frame height, scroll in lines per second.',
    defaults: { density: 1.25, scroll: 0, opacity: 0.08, blend: 'overlay' },
    make: p => new ScanlineEffect({ density: p.density, scrollSpeed: p.scroll }) },
  vignette: { stage: 61, family: 'film', doc: 'Darkens the corners.',
    defaults: { offset: 0.35, darkness: 0.55 }, make: p => new VignetteEffect({ offset: p.offset, darkness: p.darkness }) },
  noise: { stage: 62, family: 'film', doc: 'Film grain, re-seeded every frame from t.',
    defaults: { opacity: 0.06, premultiply: false, blend: 'overlay' },
    make: p => new NoiseEffect({ premultiply: p.premultiply }) },
};

// ---------------------------------------------------------------- recipes: starting points to copy into scene.js
// (e.g. const POST = [...PRESETS.neon] or a mix of two recipes written out effect by effect)
export const PRESETS = {
  off: [],
  // realistic neon: a tight, bright core glow plus a soft halo; only HDR (> 1) pixels bloom. Neutral tone mapping
  // rolls the hottest cores toward white (like a real tube) but keeps the hue; AgX/ACES would grey the neon.
  neon: [
    { type: 'bloom', id: 'core', intensity: 1.6, threshold: 1.0, smoothing: 0.15, radius: 0.4, levels: 5 },
    { type: 'bloom', id: 'halo', intensity: 0.5, threshold: 0.8, smoothing: 0.3, radius: 0.9, levels: 8 },
    { type: 'toneMapping', mode: 'NEUTRAL' },
    { type: 'hueSaturation', saturation: 0.25 },
    { type: 'chromaticAberration', offset: 0.0009 },
    { type: 'vignette', offset: 0.3, darkness: 0.6 },
    { type: 'noise', opacity: 0.045 },
  ],
  film: [
    { type: 'bloom', intensity: 0.45, threshold: 1.0, radius: 0.7 },
    { type: 'exposure', exposure: 1.3 },
    { type: 'toneMapping', mode: 'ACES_FILMIC' },
    { type: 'brightnessContrast', contrast: 0.08 },
    { type: 'chromaticAberration', offset: 0.0008 },
    { type: 'vignette', offset: 0.28, darkness: 0.7 },
    { type: 'noise', opacity: 0.10 },
  ],
  crt: [
    { type: 'bloom', intensity: 1.0, threshold: 0.7, radius: 0.6 },
    { type: 'toneMapping', mode: 'NEUTRAL' },
    { type: 'chromaticAberration', offset: 0.0022 },
    { type: 'scanline', density: 1.6, opacity: 0.18, scroll: 0.02 },
    { type: 'vignette', offset: 0.22, darkness: 0.85 },
    { type: 'noise', opacity: 0.08 },
  ],
  glitch: [
    { type: 'bloom', intensity: 0.9, threshold: 0.8 },
    { type: 'toneMapping', mode: 'AGX' },
    { type: 'glitch', strength: 0.45, rate: 8 },
    { type: 'chromaticAberration', offset: 0.0016 },
    { type: 'scanline', opacity: 0.1 },
    { type: 'noise', opacity: 0.07 },
  ],
};

// fill in defaults, check types and parameter names, sort into stage order
export function resolveEffects(list) {
  return (list || []).map(e => {
    const c = CATALOG[e.type];
    if (!c) throw new Error(`post: unknown effect type "${e.type}" (have: ${Object.keys(CATALOG).join(', ')})`);
    const id = e.id || e.type;
    for (const k of Object.keys(e)) if (!(k in c.defaults) && !['type', 'id', 'opacity', 'blend'].includes(k))
      throw new Error(`post: ${id} has no parameter "${k}" (have: ${Object.keys(c.defaults).join(', ')}, opacity, blend)`);
    return { opacity: 1, ...c.defaults, ...e, id };
  }).sort((a, b) => CATALOG[a.type].stage - CATALOG[b.type].stage);
}

const isConv = e => (e.getAttributes() & EffectAttribute.CONVOLUTION) !== 0;
const isUv = e => /mainUv/.test(e.getFragmentShader() || '');
// pack effects into EffectPasses: a new pass whenever a convolution effect would meet another convolution effect or a
// UV-transforming effect (the library cannot merge those)
function pack(chain) {
  const groups = [];
  let cur = [], conv = false, uv = false;
  for (const e of chain) {
    const c = isConv(e), u = isUv(e);
    if (cur.length && ((c && (conv || uv)) || (u && conv))) { groups.push(cur); cur = []; conv = uv = false; }
    cur.push(e); conv ||= c; uv ||= u;
  }
  if (cur.length) groups.push(cur);
  return groups;
}

export async function createPost(renderer, scene, camera, { width, height, samples = 4, effects: chainSpec = [], overlay = null, panels = null } = {}) {
  renderer.toneMapping = THREE.NoToneMapping;          // tone mapping is an effect in the chain
  const composer = new EffectComposer(renderer, { frameBufferType: THREE.HalfFloatType, multisampling: samples });
  composer.setSize(width, height, false);
  const ctx = { scene, camera };
  let effects = [], passes = [], resolved = [];
  const fade = new FadeEffect();
  const over = overlay ? new OverlayEffect(overlay) : null;

  async function build() {
    resolved = resolveEffects(chainSpec);
    effects = [];
    for (const p of resolved) {
      const effect = await CATALOG[p.type].make(p, ctx);
      if (p.blend) effect.blendMode.blendFunction = BLEND[p.blend] ?? (() => { throw new Error(`post: unknown blend ${p.blend}`); })();
      effect.blendMode.opacity.value = p.opacity;
      effects.push({ spec: p, effect });
    }
    // text (3D panels, then the 2D overlay) goes after grading, distortion, scan lines and vignette, so it stays exact
    // and crisp; only the grain lies on top of it; the fade comes last
    const all = effects.map(e => e.effect);
    const cut = effects.filter(e => CATALOG[e.spec.type].stage < 62).length;
    const before = all.slice(0, cut), after = [...(over ? [over] : []), ...all.slice(cut), fade];
    composer.addPass(new RenderPass(scene, camera));
    passes = pack(before).map(g => new EffectPass(camera, ...g));
    if (panels) {                                  // a second scene of text panels, drawn over the graded image
      const pp = new RenderPass(panels, camera); pp.clear = false; pp.ignoreBackground = true; passes.push(pp);
    }
    passes.push(...pack(after).map(g => new EffectPass(camera, ...g)));
    passes.forEach(p => composer.addPass(p));
    window.__postResolved = resolved;                // read by the render notebook for its summary line
  }

  await build();

  return {
    get resolved() { return resolved; },
    render(t, { fade: f = 1 } = {}) {
      fade.uniforms.get('fade').value = f;
      for (const { effect } of effects) effect.setTime?.(t);
      for (const p of passes) if (p.fullscreenMaterial && 'time' in p.fullscreenMaterial) p.fullscreenMaterial.time = t % 1000;   // noise, scan line scroll: a function of t
      composer.render(0);                                              // delta 0: no accumulated state
    },
  };
}
```