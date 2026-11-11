#!/usr/bin/env python3
"""Check that everything three-cheeser needs is installed and working.

Usage (inside the activated virtual environment):

    three-cheeser check                                   # the tools only
    three-cheeser check threejs-videos/neon-valley        # also a project folder + one rendered test frame
    three-cheeser check --llm qwen3.8:27b                 # also the local model (Ollama) for the agent notebook
    python check_setup.py ...                             # same, works before the package is installed

Exit code 0 = everything required works, 1 = at least one FAIL.
"""
from __future__ import annotations

import argparse
import importlib
import json
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SOFTWARE_GL_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
_status: list[str] = []
_browser_ok = False


def report(status: str, what: str, detail: str = "", hint: str = "") -> None:
    _status.append(status)
    print(f"[{status:<4}] {what}" + (f": {detail}" if detail else ""))
    if hint and status != "OK":
        print(f"        -> {hint}")


def version_of(cmd: list[str]) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        text = (out.stdout or out.stderr).strip()
        return text.splitlines()[0] if text else None
    except (OSError, subprocess.SubprocessError):
        return None


# ------------------------------------------------------------------ 1. Python
def check_python() -> None:
    v = sys.version_info
    report("OK" if v >= (3, 10) else "FAIL", "Python", f"{platform.python_version()} ({sys.executable})",
           "install Python 3.10 or newer (see README step 1)")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    report("OK" if in_venv else "WARN", "Virtual environment", "active" if in_venv else "not active",
           "activate it first (README step 2), or packages end up in your system Python")


# ------------------------------------------------------------------ 2. Python packages
def check_packages() -> None:
    try:
        mod = importlib.import_module("three_cheeser")
        report("OK", "package three-cheeser", f"{mod.__version__} ({Path(mod.__file__).parent})")
    except ImportError:
        report("FAIL", "package three-cheeser", "not installed", "in the repo folder: pip install -e .   (README step 3)")
    cli = shutil.which("three-cheeser")
    report("OK" if cli else "WARN", "command three-cheeser", cli or "not on PATH",
           "activate the venv; or use: python -m three_cheeser ...")
    required = {"playwright": "playwright", "tqdm": "tqdm", "imageio_ffmpeg": "imageio-ffmpeg"}
    for module, pip_name in required.items():
        try:
            mod = importlib.import_module(module)
            report("OK", f"package {pip_name}", getattr(mod, "__version__", "installed"))
        except ImportError:
            report("FAIL", f"package {pip_name}", "missing", f"pip install {pip_name}")
    try:
        importlib.import_module("jupyterlab")
        report("OK", "package jupyterlab", "installed")
    except ImportError:
        report("WARN", "package jupyterlab", "missing",
               'pip install -e ".[notebook]"  (only for the notebooks; the CLI does not need it)')


# ------------------------------------------------------------------ 3. Chromium + WebGL
def check_browser() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        report("FAIL", "Chromium (Playwright)", "playwright package missing", "pip install playwright")
        return
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=SOFTWARE_GL_ARGS)
            page = browser.new_page()
            page.goto("about:blank")
            gl = page.evaluate("""() => { const c = document.createElement('canvas'); const gl = c.getContext('webgl2');
                if (!gl) return null; const e = gl.getExtension('WEBGL_debug_renderer_info');
                return e ? gl.getParameter(e.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); }""")
            global _browser_ok
            _browser_ok = bool(gl)
            report("OK", "Chromium (Playwright)", browser.version)
            report("OK" if gl else "FAIL", "WebGL2 in headless Chromium", gl or "not available",
                   "update Playwright: pip install -U playwright && python -m playwright install chromium")
            browser.close()
    except Exception as exc:  # browser binary missing, missing Linux libraries, ...
        msg = str(exc).splitlines()[0][:160]
        report("FAIL", "Chromium (Playwright)", msg,
               "python -m playwright install chromium   (Linux: add --with-deps)")


# ------------------------------------------------------------------ 4. Node.js / npm
def check_node() -> None:
    node, npm = shutil.which("node"), shutil.which("npm")
    report("OK" if node else "FAIL", "Node.js", version_of([node, "--version"]) if node else "not found on PATH",
           "install Node.js LTS (README step 5), then open a NEW terminal")
    report("OK" if npm else "FAIL", "npm", version_of([npm, "--version"]) if npm else "not found on PATH",
           "npm comes with Node.js; open a NEW terminal after installing Node")


# ------------------------------------------------------------------ 5. ffmpeg
def check_ffmpeg() -> None:
    ff = shutil.which("ffmpeg")
    if ff:
        report("OK", "ffmpeg", f"{version_of([ff, '-version'])} ({ff})")
        return
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        report("OK", "ffmpeg", f"bundled by imageio-ffmpeg ({exe})")
    except Exception:
        report("FAIL", "ffmpeg", "not on PATH and imageio-ffmpeg not installed",
               "pip install imageio-ffmpeg   (or install ffmpeg system-wide, README step 6)")


# ------------------------------------------------------------------ 6. project folder + one test frame
def check_project(project: Path) -> None:
    project = project.expanduser().resolve()
    if not project.is_dir():
        report("FAIL", "Project folder", f"{project} does not exist", "pass the folder that contains index.html")
        return
    for name in ("index.html", "scene.js", "package.json"):
        p = project / name
        report("OK" if p.exists() else "FAIL", f"project file {name}", "found" if p.exists() else "missing",
               "this does not look like a project made by the skill")
    deps = json.loads((project / "package.json").read_text(encoding="utf-8")).get("dependencies", {})
    for dep, wanted in deps.items():
        pkg = project / "node_modules" / dep / "package.json"
        if not pkg.exists():
            report("FAIL", f"{dep} in node_modules", "not installed",
                   f'cd "{project}" and run: npm install   (or let `three-cheeser render` do it)')
            return
        have = json.loads(pkg.read_text(encoding="utf-8")).get("version", "?")
        report("OK", f"{dep} in node_modules", f"{have} (package.json asks for {wanted})")
    scene = (project / "scene.js").read_text(encoding="utf-8", errors="replace")
    if "./post.js" in scene:
        ok = (project / "post.js").exists()
        report("OK" if ok else "FAIL", "project file post.js", "found" if ok else "missing (scene.js imports it)",
               "copy post.js from the skill appendix, or regenerate the project")

    if not _browser_ok:
        report("FAIL", "Scene loads", "skipped: fix the Chromium line above first")
        return
    from playwright.sync_api import sync_playwright

    from .server import StaticServer
    server = StaticServer(project).start()
    url = server.url("index.html")
    errors: list[str] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=SOFTWARE_GL_ARGS)
            page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            page.set_default_timeout(180_000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            t0 = time.perf_counter()
            page.goto(url)
            page.wait_for_function("window.__ready !== undefined && typeof window.renderFrame === 'function'")
            page.evaluate("window.__ready")
            report("OK", "Scene loads", f"window.__ready resolved in {time.perf_counter() - t0:.1f} s")
            chain = page.evaluate("window.__postResolved || null")
            if chain is not None:
                report("OK", "post chain (post.js)", " -> ".join(e["id"] for e in chain) or "(none)")
            meta = page.evaluate("window.__meta || null")
            report("OK" if meta else "WARN", "window.__meta", json.dumps(meta) if meta else "not set",
                   "the notebook then falls back to 1920x1080, 60 fps, 15 s")
            w, h = (meta or {}).get("width", 1920), (meta or {}).get("height", 1080)
            page.set_viewport_size({"width": w, "height": h})
            t_test = min(1.0, float((meta or {}).get("duration", 15)) / 2)
            out = project / "render" / "check_frame.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            page.evaluate(f"window.renderFrame({t_test})")       # warm-up: first frame compiles shaders
            t0 = time.perf_counter()
            page.evaluate(f"window.renderFrame({t_test + 0.5})")
            page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": w, "height": h})
            dt = time.perf_counter() - t0
            frames = round(float((meta or {}).get("fps", 60)) * float((meta or {}).get("duration", 15)))
            report("OK", "Test frame rendered", f"{out}  ({dt:.1f} s/frame -> full clip ~{dt * frames / 60:.0f} min)")
            browser.close()
    except Exception as exc:
        report("FAIL", "Scene loads", str(exc).splitlines()[0][:160],
               "preview it in a browser (README, 'Preview a scene') and look at the developer console")
    finally:
        server.stop()
    for e in errors[:5]:
        report("WARN", "page error", e[:200])


# ------------------------------------------------------------------ 7. local model (optional)
def check_llm(model: str, host: str) -> None:
    host = host.rstrip("/")
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=10) as r:
            tags = json.loads(r.read().decode())
        report("OK", "Ollama server", host)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        report("FAIL", "Ollama server", f"{host} not reachable ({exc})",
               "install Ollama (ollama.com) and start it; or set the host of your OpenAI-compatible server")
        return
    names = [m.get("name", "") for m in tags.get("models", [])]
    have = model in names or any(n.split(":")[0] == model for n in names)
    report("OK" if have else "FAIL", f"model {model}", "pulled" if have else "not pulled",
           f"ollama pull {model}   (Qwen3.8 27B: ~17 GB, 24 GB VRAM recommended)")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="three-cheeser check", description="Check the three-cheeser setup.")
    ap.add_argument("project", nargs="?", type=Path, help="optional project folder: also load it and render one test frame")
    ap.add_argument("--llm", metavar="MODEL", help="also check a local Ollama model, e.g. qwen3.8:27b")
    ap.add_argument("--llm-host", default="http://localhost:11434", help="Ollama host (default %(default)s)")
    args = ap.parse_args(argv)
    print(f"System: {platform.system()} {platform.release()} ({platform.machine()})\n")
    check_python()
    check_packages()
    check_browser()
    check_node()
    check_ffmpeg()
    if args.project:
        print()
        check_project(args.project)
    if args.llm:
        print()
        check_llm(args.llm, args.llm_host)
    fails, warns = _status.count("FAIL"), _status.count("WARN")
    print(f"\n{len(_status)} checks: {len(_status) - fails - warns} OK, {warns} warnings, {fails} failed.")
    print("Ready to render." if not fails else "Fix the FAIL lines above, then run this again.")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
