"""Access to the three-cheeser skill: the single source of truth for the interview, the code rules and post.js."""
from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

APPENDIX_HEADING = "## Appendix: post.js"


def skill_path() -> Path:
    """SKILL.md shipped inside the package (normal install), else the repo copy (editable install / source tree)."""
    try:
        p = Path(str(resources.files("three_cheeser").joinpath("data/SKILL.md")))
        if p.is_file():
            return p
    except (ModuleNotFoundError, FileNotFoundError):
        pass
    repo = Path(__file__).resolve().parents[2] / "skills" / "three-cheeser" / "SKILL.md"
    if repo.is_file():
        return repo
    raise FileNotFoundError("SKILL.md not found: reinstall three-cheeser or pass skill_path explicitly")


def load_skill(path: Path | None = None) -> str:
    return Path(path or skill_path()).read_text(encoding="utf-8")


def skill_body(text: str) -> str:
    """The skill without its YAML front matter and without the post.js appendix (the harness writes post.js)."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    return text.split(APPENDIX_HEADING)[0].rstrip() + "\n"


def post_js(text: str | None = None) -> str:
    """The post.js source from the skill's appendix (copied verbatim into every project)."""
    text = text if text is not None else load_skill()
    tail = text.split(APPENDIX_HEADING, 1)
    if len(tail) < 2:
        raise ValueError("the skill has no post.js appendix")
    m = re.search(r"```js\n(.*?)\n```", tail[1], flags=re.S)
    if not m:
        raise ValueError("the post.js appendix has no ```js block")
    return m.group(1) + "\n"
