"""Command line: three-cheeser render | stills | check | create."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _frame_range(text: str | None):
    if not text:
        return None
    a, b = text.split(":")
    return int(a), int(b)


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("project", type=Path, help="project folder (contains index.html, scene.js, package.json)")
    p.add_argument("-o", "--output", type=Path, default=None,
                   help="output folder for frames, stills and the video (default: PROJECT/render)")
    p.add_argument("--gpu", action="store_true", help="use the host GPU (much faster on a desktop with a GPU)")
    p.add_argument("--headed", action="store_true", help="show the browser window")
    p.add_argument("--timeout", type=float, default=300, help="per-frame timeout in seconds (default %(default)s)")
    p.add_argument("--no-npm", action="store_true", help="do not run npm install when node packages are missing")
    p.add_argument("--npm", type=Path, default=None,
                   help="path to npm (or its folder) if it is not found automatically, e.g. ~/.nvm/versions/node/v22.11.0/bin/npm")


def _renderer(args, **extra):
    from .renderer import ThreejsRender
    return ThreejsRender(args.project, output_dir=args.output, use_gpu=args.gpu, headless=not args.headed,
                         frame_timeout_s=args.timeout, install_node_deps=not args.no_npm, npm_bin=args.npm, **extra)


def _print_summary(summary: dict) -> None:
    for k, v in summary.items():
        print(f"{k:11}: {v}")


def cmd_render(args) -> int:
    r = _renderer(args, video_path=args.video, fps=args.fps, duration=args.duration, width=args.width, height=args.height)
    try:
        _print_summary(r.setup())
        rng = _frame_range(args.frames)
        r.render_frames(rng, resume=not args.no_resume)
        video = r.encode(rng, crf=args.crf, preset=args.preset)
        info = r.verify(video)
        start, end = rng or (0, r.n_frames)
        ok = info["frames"] == end - start
        print(f"check: {info['frames']} frames, {info['duration']}, {info['size_mb']} MB -> {'OK' if ok else 'FRAME COUNT MISMATCH'}")
        if args.delete_frames and ok:
            print(f"deleted {r.delete_frames()} frames")
        return 0 if ok else 1
    finally:
        r.close()


def cmd_stills(args) -> int:
    r = _renderer(args)
    try:
        _print_summary(r.setup())
        times = [float(t) for t in args.times.split(",")] if args.times else None
        for p in r.render_stills(times):
            print(p)
        return 0
    finally:
        r.close()


def cmd_check(args) -> int:
    from .check import main as check_main
    argv = ([str(args.project)] if args.project else []) + (["--llm", args.llm] if args.llm else []) + ["--llm-host", args.llm_host]
    return check_main(argv)


def cmd_create(args) -> int:
    from .agent import VideoAgent
    from .llm import LocalLLM
    llm = LocalLLM(model=args.model, host=args.host, backend=args.backend, num_ctx=args.num_ctx, think=args.think)
    agent = VideoAgent(llm, videos_dir=args.videos, npm_bin=args.npm)
    idea = args.idea or input("Your rough idea for the video: ")
    if not agent.interview(idea):
        print("stopped before the prompt was approved")
        return 1
    project = agent.write_code()
    errors = agent.check_and_fix(max_rounds=args.fix_rounds)
    print(f"\nproject: {project}")
    print("loads cleanly" if not errors else "still has errors:\n  " + "\n  ".join(errors))
    print(f"render it with: three-cheeser render \"{project}\"")
    return 0 if not errors else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="three-cheeser", description="Deterministic Three.js explainer videos to MP4.")
    from . import __version__
    ap.add_argument("--version", action="version", version=f"three-cheeser {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("render", help="render a project folder to MP4 (exactly as its code defines)")
    _common(p)
    p.add_argument("--video", type=Path, default=None, help="video file (default: OUTPUT/<title>.mp4)")
    p.add_argument("--frames", metavar="START:END", help="render only this frame range (end exclusive)")
    p.add_argument("--fps", type=int, help="override window.__meta.fps")
    p.add_argument("--duration", type=float, help="override window.__meta.duration (seconds)")
    p.add_argument("--width", type=int, help="override window.__meta.width")
    p.add_argument("--height", type=int, help="override window.__meta.height")
    p.add_argument("--crf", type=int, default=16, help="x264 quality, lower = better (default %(default)s)")
    p.add_argument("--preset", default="slow", help="x264 preset (default %(default)s)")
    p.add_argument("--no-resume", action="store_true", help="render every frame again")
    p.add_argument("--delete-frames", action="store_true", help="delete the PNG frames after a successful encode")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("stills", help="render a few still frames to check a project")
    _common(p)
    p.add_argument("--times", help="comma-separated seconds, e.g. 1,5.5,10 (default: the middle of every second)")
    p.set_defaults(func=cmd_stills)

    p = sub.add_parser("check", help="check the installation (and optionally a project and a local model)")
    p.add_argument("project", nargs="?", type=Path)
    p.add_argument("--llm", metavar="MODEL", help="also check a local Ollama model, e.g. qwen3.8:27b")
    p.add_argument("--llm-host", default="http://localhost:11434")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("create", help="interview + code generation with a local model (same as the agent notebook)")
    p.add_argument("idea", nargs="?", help="rough idea (asked interactively if omitted)")
    p.add_argument("--videos", type=Path, default=Path("threejs-videos"), help="where new project folders go")
    p.add_argument("--model", default="qwen3.8:27b")
    p.add_argument("--host", default="http://localhost:11434")
    p.add_argument("--backend", choices=["ollama", "openai"], default="ollama",
                   help="ollama = native Ollama API; openai = any OpenAI-compatible server (LM Studio, llama.cpp, vLLM)")
    p.add_argument("--num-ctx", type=int, default=40960, help="context window to request from Ollama")
    p.add_argument("--think", default=None, help="Ollama thinking: true/false/low/medium/high (default: model default)")
    p.add_argument("--fix-rounds", type=int, default=3, help="how often to send page errors back for a fix")
    p.add_argument("--npm", type=Path, default=None, help="path to npm (or its folder) if it is not found automatically")
    p.set_defaults(func=cmd_create)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\ninterrupted")
        return 130
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
