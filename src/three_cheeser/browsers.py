"""Make Playwright find its browsers when the kernel's environment differs from the shell's.

`python -m playwright install chromium` puts browsers in ~/.cache/ms-playwright (Linux), or $XDG_CACHE_HOME if set.
Editors installed as Flatpak or Snap (VSCodium, VS Code, ...) give their processes, and so the Jupyter kernel,
a private XDG_CACHE_HOME such as ~/.var/app/com.vscodium.codium/cache, where nothing is installed. If that is
the case and ~/.cache/ms-playwright has browsers, point PLAYWRIGHT_BROWSERS_PATH there before Playwright starts.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def in_flatpak() -> bool:
    return Path("/.flatpak-info").exists() or "FLATPAK_ID" in os.environ


def in_snap() -> bool:
    return "SNAP" in os.environ


def browsers_dir() -> Path:
    """Where Playwright will look for browsers in this process."""
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]).expanduser()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "ms-playwright"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ms-playwright"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "ms-playwright"


def _has_chromium(folder: Path) -> bool:
    return folder.is_dir() and any(folder.glob("chromium*"))


def ensure_browsers_path() -> str | None:
    """If this process looks in an empty browser folder but ~/.cache/ms-playwright has browsers, use that one.
    Returns the folder it switched to, or None."""
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or sys.platform != "linux":
        return None
    here, home_cache = browsers_dir(), Path.home() / ".cache" / "ms-playwright"
    if here != home_cache and not _has_chromium(here) and _has_chromium(home_cache):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(home_cache)
        return str(home_cache)
    return None


def launch_error_hint(exc: Exception) -> str:
    """A readable explanation for a failed Chromium launch."""
    msg = str(exc)
    sandbox = "Flatpak" if in_flatpak() else "Snap" if in_snap() else None
    lines = [msg.splitlines()[0] if msg else type(exc).__name__]
    if "Executable doesn't exist" in msg:
        lines.append(f"Playwright looks for browsers in {browsers_dir()}. Install them for this Python with:")
        lines.append(f'  "{sys.executable}" -m playwright install chromium      (in a notebook: !"{sys.executable}" -m playwright install chromium)')
    elif "error while loading shared libraries" in msg or "Host system is missing dependencies" in msg:
        lines.append("Chromium is missing system libraries: python -m playwright install-deps chromium  (needs sudo)")
    if sandbox:
        lines.append(f"This Python runs inside a {sandbox} sandbox (your editor is installed as {sandbox}), which "
                     "changes paths and may lack libraries Chromium needs. If it keeps failing: start "
                     "`jupyter lab` from a terminal, install the editor natively, or use `three-cheeser render`.")
    return "\n".join(lines)
