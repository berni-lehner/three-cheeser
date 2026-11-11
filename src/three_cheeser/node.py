"""Find npm / node even when they are not on the PATH of the current process.

Jupyter (started from a desktop launcher, VS Code or a service) often does not read ~/.bashrc, so version managers
that put Node on the PATH only in interactive shells (nvm, fnm, volta, asdf, n) are invisible to the kernel even
though `npm` works in a terminal. We look on the PATH first, then in the usual install locations, and run npm with
its own folder prepended to PATH (npm is a `#!/usr/bin/env node` script and needs node next to it).

Override: pass npm_bin=..., set NPM_BIN in the notebook, `--npm` on the CLI, or the THREE_CHEESER_NPM variable.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import sys
from pathlib import Path

ENV_VAR = "THREE_CHEESER_NPM"


def _version_key(path: str) -> tuple:
    m = re.search(r"v?(\d+)\.(\d+)\.(\d+)", path)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _candidates() -> list[str]:
    home = Path.home()
    win = sys.platform == "win32"
    exe = "npm.cmd" if win else "npm"
    newest = lambda pattern: sorted(glob.glob(str(pattern)), key=_version_key, reverse=True)
    c: list[str] = []
    nvm_dir = Path(os.environ.get("NVM_DIR", home / ".nvm"))
    c += newest(nvm_dir / "versions" / "node" / "*" / "bin" / "npm")                        # nvm
    for base in (home / ".local" / "share" / "fnm", home / ".fnm", home / "Library" / "Application Support" / "fnm"):
        c += newest(base / "node-versions" / "*" / "installation" / "bin" / "npm")         # fnm
    c += [str(home / ".volta" / "bin" / exe), str(home / ".asdf" / "shims" / "npm")]         # volta, asdf
    c += newest(home / ".local" / "share" / "mise" / "installs" / "node" / "*" / "bin" / "npm")  # mise
    c += ["/usr/local/bin/npm", "/usr/bin/npm", "/snap/bin/npm", "/opt/homebrew/bin/npm"]
    c += newest("/opt/node*/bin/npm")
    if win:
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if os.environ.get(var):
                c.append(str(Path(os.environ[var]) / "nodejs" / "npm.cmd"))
        if os.environ.get("NVM_SYMLINK"):                                                    # nvm-windows
            c.append(str(Path(os.environ["NVM_SYMLINK"]) / "npm.cmd"))
        if os.environ.get("APPDATA"):
            c += newest(Path(os.environ["APPDATA"]) / "nvm" / "v*" / "npm.cmd")
    return c


def find_npm(explicit: Path | str | None = None) -> str | None:
    """npm: an explicit path, $THREE_CHEESER_NPM, the PATH, then the usual install locations. None if not found."""
    for p in (explicit, os.environ.get(ENV_VAR)):
        if p:
            p = Path(p).expanduser()
            if p.is_dir():                                    # a folder such as ~/.nvm/versions/node/v22.11.0/bin
                p = p / ("npm.cmd" if sys.platform == "win32" else "npm")
            if not p.exists():
                raise FileNotFoundError(f"npm not found at {p}")
            return str(p)
    found = shutil.which("npm")
    if found:
        return found
    for cand in _candidates():
        if Path(cand).is_file() and os.access(cand, os.X_OK):
            return cand
    return None


def find_node(npm: str | None = None) -> str | None:
    """node next to npm (same install), else on the PATH."""
    if npm:
        here = Path(npm).parent / ("node.exe" if sys.platform == "win32" else "node")
        if here.exists():
            return str(here)
    return shutil.which("node")


def npm_env(npm: str) -> dict:
    """The current environment with npm's folder (and so node) first on PATH."""
    env = dict(os.environ)
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")
    return env


def npm_not_found_message() -> str:
    return ("npm not found by this Python process (Node may only be on the PATH of interactive shells, e.g. nvm). "
            "In a terminal run `which npm` (Windows: `where npm`) and pass that path: NPM_BIN in the notebook, "
            f"--npm on the command line, or the {ENV_VAR} environment variable. "
            "Or run `npm install` once in the project folder yourself.")
