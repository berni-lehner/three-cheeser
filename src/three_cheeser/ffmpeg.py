"""ffmpeg helpers: find a binary, encode numbered PNG frames to H.264, read a video back."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path


def find_ffmpeg(explicit: Path | str | None = None) -> str:
    """An explicit path, else ffmpeg on PATH, else the binary bundled with imageio-ffmpeg."""
    if explicit:
        return str(Path(explicit))
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise RuntimeError("ffmpeg not found: install it, `pip install imageio-ffmpeg`, or pass ffmpeg_bin") from exc


def encode_frames(ffmpeg: str, pattern: Path, *, start: int, count: int, fps: int, out: Path,
                  crf: int = 16, preset: str = "slow", pix_fmt: str = "yuv420p", title: str | None = None) -> Path:
    """Encode `pattern` (e.g. frames/f_%05d.png) to MP4. Writes to a temporary .mp4 first and renames it only when
    ffmpeg succeeds, so an interrupted encode never leaves a short file that still plays."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".partial.mp4")
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-stats",
           "-framerate", str(fps), "-start_number", str(start), "-i", str(pattern), "-frames:v", str(count),
           "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", pix_fmt, "-movflags", "+faststart"]
    if title:
        cmd += ["-metadata", f"title={title}"]
    subprocess.run(cmd + [str(tmp)], check=True)
    tmp.replace(out)
    return out


def probe_video(ffmpeg: str, video: Path) -> dict:
    """Duration, stream line and decoded frame count of a video file."""
    video = Path(video)
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)], capture_output=True, text=True).stderr
    decoded = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video), "-map", "0:v:0", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
    frames = re.findall(r"frame=\s*(\d+)", decoded)
    dur, stream = re.search(r"Duration: ([^,]+)", info), re.search(r"Video: (.*)", info)
    return {"path": str(video), "size_mb": round(video.stat().st_size / 1e6, 1),
            "duration": dur.group(1) if dur else None, "stream": stream.group(1) if stream else None,
            "frames": int(frames[-1]) if frames else None}
