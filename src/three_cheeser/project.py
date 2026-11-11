"""Project folder helpers: templates, writing a new project, code fingerprint, node dependencies."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path

from .node import find_npm, npm_env, npm_not_found_message
from .skill import post_js

THREE_VERSION = "0.186.1"
POSTPROCESSING_VERSION = "6.39.6"

INDEX_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>
<style>html,body{{margin:0;background:#000;overflow:hidden}}canvas{{display:block}}</style>
<script type="importmap">{{"imports":{{"three":"./node_modules/three/build/three.module.js",
"three/addons/":"./node_modules/three/examples/jsm/",
"postprocessing":"./node_modules/postprocessing/build/index.js"}}}}</script></head>
<body><script type="module" src="./scene.js"></script></body></html>
"""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "video"


def package_json(name: str, extra: dict | None = None) -> str:
    deps = {"three": THREE_VERSION, "postprocessing": POSTPROCESSING_VERSION, **(extra or {})}
    return json.dumps({"name": slug(name), "private": True, "dependencies": deps}, indent=2) + "\n"


def write_project(folder: Path, *, title: str, scene_js: str, prompt_md: str | None = None,
                  extra_files: dict[str, str] | None = None, skill_text: str | None = None) -> Path:
    """Create or update a project folder in the layout the skill describes. index.html, package.json and post.js
    come from templates and the skill; scene.js (and PROMPT.md) come from the caller."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.html").write_text(INDEX_HTML.format(title=title), encoding="utf-8")
    (folder / "package.json").write_text(package_json(folder.name), encoding="utf-8")
    (folder / "post.js").write_text(post_js(skill_text), encoding="utf-8")
    (folder / "scene.js").write_text(scene_js, encoding="utf-8")
    if prompt_md is not None:
        (folder / "PROMPT.md").write_text(prompt_md.strip() + "\n", encoding="utf-8")
    for rel, content in (extra_files or {}).items():
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return folder


def code_hash(project_dir: Path) -> str:
    """Fingerprint of everything that decides the pixels: index.html, the .js/.mjs files and package.json in the
    project folder, and every file under assets/. A change means rendered frames are stale."""
    project_dir = Path(project_dir)
    files = [p for p in project_dir.iterdir() if p.is_file() and
             (p.suffix in (".html", ".js", ".mjs") or p.name == "package.json")]
    assets = project_dir / "assets"
    if assets.is_dir():
        files += [p for p in assets.rglob("*") if p.is_file()]
    h = hashlib.sha1()
    for p in sorted(files):
        h.update(p.relative_to(project_dir).as_posix().encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def missing_node_deps(project_dir: Path) -> list[str]:
    pkg = Path(project_dir) / "package.json"
    if not pkg.exists():
        return []
    deps = json.loads(pkg.read_text(encoding="utf-8")).get("dependencies", {})
    return [d for d in deps if not (Path(project_dir) / "node_modules" / d / "package.json").exists()]


def ensure_node_deps(project_dir: Path, install: bool = True, npm_bin: Path | str | None = None) -> None:
    """Run `npm install` when a package from package.json is missing in node_modules."""
    missing = missing_node_deps(project_dir)
    if not missing:
        return
    print("missing node packages:", ", ".join(missing))
    if not install:
        raise RuntimeError("node packages missing and install_node_deps=False: run `npm install` in the project folder")
    npm = find_npm(npm_bin)
    if npm is None:
        raise RuntimeError(npm_not_found_message())
    print(f"npm install ... ({npm})")
    subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=project_dir, env=npm_env(npm), check=True)
