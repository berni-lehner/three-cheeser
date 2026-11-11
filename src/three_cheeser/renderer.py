"""ThreejsRender: open a t-driven Three.js project in headless Chromium and render it frame by frame to MP4."""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from playwright.async_api import async_playwright

from .browsers import ensure_browsers_path, launch_error_hint
from .ffmpeg import encode_frames, find_ffmpeg, probe_video
from .project import code_hash, ensure_node_deps, slug
from .server import StaticServer
from .worker import AsyncWorker

try:
    from tqdm.auto import tqdm
except ImportError:                      # plain prints instead of a progress bar
    tqdm = None


class ThreejsRender:
    """Render a project folder that follows the render contract to MP4.

    Contract: `window.__meta = {title, width, height, fps, duration}`, `window.__ready` (Promise) and
    `window.renderFrame(t)` (synchronous, a pure function of t). The project renders exactly as its code defines,
    post-processing included. Frames are reused on resume only while the code, size and fps are unchanged.

        with ThreejsRender("threejs-videos/neon-valley", use_gpu=True) as r:
            r.render_frames(); video = r.encode(); print(r.verify())
    """

    SOFTWARE_GL_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
    GPU_ARGS = ["--ignore-gpu-blocklist", "--enable-gpu", "--enable-gpu-rasterization"]

    def __init__(self, project_dir: Path | str, *, entry_html: str = "index.html",
                 output_dir: Path | str | None = None, frames_dir: Path | str | None = None,
                 stills_dir: Path | str | None = None, video_path: Path | str | None = None,
                 width: int | None = None, height: int | None = None,
                 fps: int | None = None, duration: float | None = None,
                 use_gpu: bool = False, headless: bool = True,
                 frame_timeout_s: float = 300, restart_every: int = 300, max_retries: int = 3,
                 install_node_deps: bool = True, ffmpeg_bin: Path | str | None = None,
                 npm_bin: Path | str | None = None):
        self.project_dir = Path(project_dir).expanduser().resolve()
        self.entry_html = entry_html
        self.output_dir = Path(output_dir).expanduser().resolve() if output_dir else self.project_dir / "render"
        self.frames_dir = Path(frames_dir) if frames_dir else self.output_dir / "frames"
        self.stills_dir = Path(stills_dir) if stills_dir else self.output_dir / "stills"
        self._video_path = Path(video_path) if video_path else None
        self._overrides = {"width": width, "height": height, "fps": fps, "duration": duration}
        self.use_gpu, self.headless = use_gpu, headless
        self.frame_timeout_s, self.restart_every, self.max_retries = frame_timeout_s, restart_every, max_retries
        self.install_node_deps = install_node_deps
        self._ffmpeg_bin = ffmpeg_bin
        self.npm_bin = npm_bin                     # None = PATH, then nvm / fnm / volta / ... locations
        switched = ensure_browsers_path()          # Flatpak / Snap editors: use the browsers in ~/.cache/ms-playwright
        if switched:
            print(f"using the Playwright browsers in {switched}")
        self._worker = AsyncWorker()
        self._server = StaticServer(self.project_dir)
        self.url: str | None = None
        self.meta: dict = {}
        self.gl_renderer: str | None = None
        self.post_chain: list[dict] | None = None      # the post chain scene.js defines (via post.js)
        self.width = self.height = self.fps = None
        self.duration: float | None = None
        self.title = self.project_dir.name

    # ------------------------------------------------------------------ properties
    @property
    def n_frames(self) -> int:
        return round(self.fps * self.duration)

    @property
    def video_path(self) -> Path:
        return self._video_path or self.output_dir / f"{slug(self.title)}.mp4"

    @property
    def ffmpeg(self) -> str:
        return find_ffmpeg(self._ffmpeg_bin)

    def frame_path(self, index: int) -> Path:
        return self.frames_dir / f"f_{index:05d}.png"

    def code_hash(self) -> str:
        return code_hash(self.project_dir)

    # ------------------------------------------------------------------ setup / teardown
    def setup(self) -> dict:
        """Check the project, npm install if needed, start the server, load the page once and read its metadata."""
        entry = self.project_dir / self.entry_html
        if not entry.exists():
            raise FileNotFoundError(f"{entry} not found: is this a project folder made by the skill?")
        ensure_node_deps(self.project_dir, self.install_node_deps, self.npm_bin)
        for d in (self.output_dir, self.frames_dir, self.stills_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._server.start()
        self.url = self._server.url(self.entry_html)
        self.meta, self.gl_renderer, self.post_chain = self._worker.run(self._probe)
        o = self._overrides
        self.width = int(o["width"] or self.meta.get("width", 1920))
        self.height = int(o["height"] or self.meta.get("height", 1080))
        self.fps = int(o["fps"] or self.meta.get("fps", 60))
        self.duration = float(o["duration"] or self.meta.get("duration", 15))
        self.title = self.meta.get("title") or self.project_dir.name
        return self.summary()

    def summary(self) -> dict:
        return {"title": self.title, "size": f"{self.width}x{self.height}", "fps": self.fps,
                "duration_s": self.duration, "frames": self.n_frames, "webgl": self.gl_renderer,
                "post": self.chain_text(self.post_chain), "code": self.code_hash(),
                "frames_dir": str(self.frames_dir), "video": str(self.video_path), "ffmpeg": self.ffmpeg}

    def close(self) -> None:
        self._server.stop()
        self._worker.close()

    def __enter__(self):
        self.setup()
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------------ rendering
    def render_stills(self, times: list[float] | None = None, *, jpeg: bool = False) -> list[Path]:
        """Render single frames at the given seconds (default: the middle of every second, plus the last frame)."""
        self._require_setup()
        times = times or [i + 0.5 for i in range(int(self.duration))] + [self.duration - 1 / self.fps]
        return self._worker.run(self._stills_job, [float(t) for t in times], jpeg)

    def render_frames(self, frame_range: tuple[int, int] | None = None, resume: bool = True) -> None:
        """Render f_00000.png ... Existing frames are skipped while the code is unchanged; stale frames are deleted."""
        self._require_setup()
        start, end = frame_range or (0, self.n_frames)
        self._check_manifest(resume)
        todo = [f for f in range(start, end) if not (resume and self.frame_path(f).exists())]
        print(f"{end - start - len(todo)} frames already on disk, {len(todo)} to render")
        if todo:
            self._worker.run(self._frames_job, todo)

    def missing_frames(self, frame_range: tuple[int, int] | None = None) -> list[int]:
        start, end = frame_range or (0, self.n_frames)
        return [f for f in range(start, end) if not self.frame_path(f).exists()]

    def encode(self, frame_range: tuple[int, int] | None = None, *, crf: int = 16,
               preset: str = "slow", pix_fmt: str = "yuv420p") -> Path:
        self._require_setup()
        start, end = frame_range or (0, self.n_frames)
        missing = self.missing_frames((start, end))
        if missing:
            raise RuntimeError(f"{len(missing)} frames missing (first: {missing[0]}): run render_frames again")
        out = encode_frames(self.ffmpeg, self.frames_dir / "f_%05d.png", start=start, count=end - start, fps=self.fps,
                            out=self.video_path, crf=crf, preset=preset, pix_fmt=pix_fmt, title=self.title)
        print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")
        return out

    def verify(self, video: Path | None = None) -> dict:
        return probe_video(self.ffmpeg, Path(video) if video else self.video_path)

    def delete_frames(self) -> int:
        n = 0
        for p in self.frames_dir.glob("f_*.png"):
            p.unlink()
            n += 1
        (self.frames_dir / "_render.json").unlink(missing_ok=True)
        return n

    def check_page(self) -> list[str]:
        """Load the page once and return its errors ([] = it loads and renders). Used by the local-model agent."""
        self._server.start()
        self.url = self._server.url(self.entry_html)
        return self._worker.run(self._check_job)

    # ------------------------------------------------------------------ internals
    def _require_setup(self):
        if self.url is None or self.fps is None:
            raise RuntimeError("call setup() first")

    def _check_manifest(self, resume: bool):
        """Frames on disk are reused only if they come from the same code, size and fps; otherwise they are deleted
        and everything is rendered again, so the video always shows what the code defines."""
        path = self.frames_dir / "_render.json"
        want = {"code": self.code_hash(), "size": f"{self.width}x{self.height}", "fps": self.fps}
        if any(self.frames_dir.glob("f_*.png")):
            have = json.loads(path.read_text()) if path.exists() else {}
            stale = [k for k in want if have.get(k) != want[k]]
            if stale and resume:
                print(f"frames on disk are stale ({', '.join(stale)} changed): deleting them, rendering again")
                self.delete_frames()
        path.write_text(json.dumps(want, indent=2))

    async def _open(self, pw, width, height):
        try:
            browser = await pw.chromium.launch(headless=self.headless, args=self.GPU_ARGS if self.use_gpu else self.SOFTWARE_GL_ARGS)
        except Exception as exc:
            raise RuntimeError(launch_error_hint(exc)) from None
        page = await browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        page.set_default_timeout(self.frame_timeout_s * 1000)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        await page.goto(self.url)
        deadline = time.perf_counter() + self.frame_timeout_s
        while not await page.evaluate("window.__ready !== undefined && typeof window.renderFrame === 'function'"):
            if errors or time.perf_counter() > deadline:   # a broken scene: fail now, not after the timeout
                await browser.close()
                raise RuntimeError("page did not get ready:\n  " + "\n  ".join(errors or ["timeout"]))
            await asyncio.sleep(0.25)
        await page.evaluate("window.__ready")
        for e in errors:
            print("[page error]", e)
        return browser, page

    async def _shoot(self, page, t: float, path: Path, jpeg: bool = False):
        await page.evaluate(f"""() => {{ window.renderFrame({t!r});
            const c = document.querySelector('canvas'); const gl = c.getContext('webgl2') || c.getContext('webgl'); gl.finish(); }}""")
        tmp = path.with_name(path.stem + ".tmp" + path.suffix)
        kind = {"type": "jpeg", "quality": 92} if jpeg else {"type": "png"}
        await page.screenshot(path=str(tmp), clip={"x": 0, "y": 0, "width": self.width, "height": self.height}, **kind)
        tmp.replace(path)        # atomic: a crash never leaves a half-written frame behind

    async def _probe(self):
        o = self._overrides
        async with async_playwright() as pw:
            browser, page = await self._open(pw, o["width"] or 1920, o["height"] or 1080)
            meta = await page.evaluate("window.__meta || {}")
            post_chain = await page.evaluate("window.__postResolved || null")
            gl = await page.evaluate("""() => { const gl = document.querySelector('canvas').getContext('webgl2');
                const ext = gl.getExtension('WEBGL_debug_renderer_info');
                return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); }""")
            await browser.close()
        return meta, gl, post_chain

    async def _check_job(self):
        """Load, then render the first, middle and last frame; collect every error instead of raising."""
        errors: list[str] = []
        async with async_playwright() as pw:
            try:
                browser, page = await self._open(pw, 1920, 1080)
            except Exception as exc:
                return [str(exc)]
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            try:
                meta = await page.evaluate("window.__meta || null")
                if not meta:
                    errors.append("window.__meta is not set")
                d = float((meta or {}).get("duration", 10))
                for t in (0.0, d / 2, max(0.0, d - 0.05)):
                    await page.evaluate(f"window.renderFrame({t})")
            except Exception as exc:
                errors.append(f"renderFrame failed: {exc}")
            await browser.close()
        return errors

    async def _stills_job(self, times, jpeg):
        out = []
        async with async_playwright() as pw:
            browser, page = await self._open(pw, self.width, self.height)
            for t in times:
                path = self.stills_dir / f"t_{t:06.2f}.{'jpg' if jpeg else 'png'}"
                t0 = time.perf_counter()
                await self._shoot(page, t, path, jpeg)
                print(f"t={t:6.2f}s  {time.perf_counter() - t0:5.1f}s  -> {path.name}")
                out.append(path)
            await browser.close()
        return out

    async def _frames_job(self, todo):
        bar = tqdm(total=len(todo), unit="frame") if tqdm else None
        t_start = time.perf_counter()
        async with async_playwright() as pw:
            browser = page = None
            since_restart = 0
            for k, f in enumerate(todo):
                for attempt in range(1, self.max_retries + 1):
                    try:
                        if page is None or since_restart >= self.restart_every:
                            if browser:
                                await browser.close()
                            browser, page = await self._open(pw, self.width, self.height)
                            since_restart = 0
                        await self._shoot(page, f / self.fps, self.frame_path(f))
                        since_restart += 1
                        break
                    except Exception as exc:
                        print(f"frame {f}: attempt {attempt} failed ({type(exc).__name__}: {exc}): restarting browser")
                        try:
                            if browser:
                                await browser.close()
                        except Exception:
                            pass
                        browser = page = None
                        if attempt == self.max_retries:
                            raise
                if bar:
                    bar.update(1)
                elif k % 30 == 0:
                    rate = (time.perf_counter() - t_start) / (k + 1)
                    print(f"frame {f} ({k + 1}/{len(todo)}) {rate:.1f} s/frame, ~{rate * (len(todo) - k - 1) / 60:.0f} min left")
            if browser:
                await browser.close()
        if bar:
            bar.close()
        print(f"rendered {len(todo)} frames in {(time.perf_counter() - t_start) / 60:.1f} min")

    @staticmethod
    def chain_text(chain: list[dict] | None) -> str:
        if chain is None:
            return "written into scene.js (no post.js)"
        return " → ".join(e["id"] if e["id"] == e["type"] else f"{e['id']}({e['type']})" for e in chain) or "(none)"
