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
