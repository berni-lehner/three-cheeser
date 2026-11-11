"""VideoAgent: runs the three-cheeser skill (steps 1-5) with a local model.

The skill (SKILL.md) is the model's instructions; a short preamble adapts it to a plain chat without tools.
The agent interviews you, gets a production prompt approved, writes the project folder (scene.js from the model;
index.html, package.json and post.js from templates and the skill), loads the page in Chromium and sends any
errors back to the model until the scene loads and renders.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from .llm import LocalLLM
from .project import ensure_node_deps, slug, write_project
from .skill import load_skill, skill_body

PREAMBLE = """You run the three-cheeser skill below in a plain chat. You have no tools: you cannot show
multiple-choice dialogs, run code, render stills or read files. Adapt the skill like this.

INTERVIEW (steps 1 and 2)
- Ask at most 4 questions per message, numbered 1., 2., ... Give each question 2 to 4 lettered options
  (a) (b) (c), with the recommended option first and marked "(recommended)". The user can answer briefly,
  e.g. "1a 2b 3: slower camera". Questions the user already answered are not asked again.
- After each answer, restate in 1 to 3 short lines what is now decided, then ask the next round. Follow the
  rounds of the grilling playbook (section 2), including the post-processing round.
- Stop asking when every item of the anatomy (section 1) is decided, or when the user asks for the prompt.

PROMPT (steps 3 and 4)
- Write the complete production prompt between a line <prompt> and a line </prompt>, nothing else inside,
  then one line asking the user to approve it or say what to change.
- For every change request, write the complete revised prompt again between <prompt> and </prompt>.

CODE (step 5, only after the user message starts with APPROVED)
- First a line <project name="kebab-case-folder-name" title="Video title"/>.
- Then the complete scene.js between a line <file path="scene.js"> and a line </file>. No markdown fences
  inside the block, no placeholders, no "..." gaps: the file must run as is.
- The harness writes index.html (import map for "three", "three/addons/" and "postprocessing"), package.json
  (three 0.186.1, postprocessing 6.39.6), PROMPT.md and post.js (the skill appendix; you do not see it). Never
  write those files. Use post.js only like this:
    import { createPost } from './post.js';
    const POST = [ /* effects from the post-processing table */ ];
    const post = await createPost(renderer, scene, camera, { width: W, height: H, samples: 4, effects: POST, overlay: ovTex });
    ... at the end of renderFrame(t): post.render(t, { fade });
- Follow the render contract exactly: window.__meta first, window.__ready, window.renderFrame(t) as a pure
  function of t. No Math.random, Date, performance.now or requestAnimationFrame; no network URLs; system fonts.

FIXES
- When the harness reports page errors, or the user asks for a change after the code exists, answer with the
  complete corrected scene.js in a <file path="scene.js"> block, plus at most 3 lines on what you changed.
"""

_PROMPT = re.compile(r"<prompt>\s*(.*?)\s*</prompt>", re.S)
_FILE = re.compile(r'<file\s+path="([^"]+)"\s*>\s*\n?(.*?)\n?\s*</file>', re.S)
_PROJECT = re.compile(r'<project\s+name="([^"]+)"(?:\s+title="([^"]*)")?\s*/?>')
_FENCE = re.compile(r"\A```[\w-]*\n(.*?)\n```\s*\Z", re.S)
HARNESS_FILES = {"index.html", "package.json", "post.js", "PROMPT.md"}
FORBIDDEN = [(r"Math\.random\s*\(", "Math.random() (use a seeded PRNG such as mulberry32)"),
             (r"Date\.now\s*\(|new Date\s*\(", "Date (frames must be a pure function of t)"),
             (r"performance\.now\s*\(", "performance.now() (frames must be a pure function of t)"),
             (r"requestAnimationFrame\s*\(", "requestAnimationFrame (renderFrame(t) is called by the renderer)"),
             (r"""(?:from|import\s*\(|fetch\s*\()\s*['"]https?://""", "a network URL (the render browser may be offline)")]
REQUIRED = [("window.__meta", "window.__meta is not set"), ("window.renderFrame", "window.renderFrame is not set"),
            ("window.__ready", "window.__ready is not set")]


def extract_prompt(text: str) -> str | None:
    m = _PROMPT.findall(text)
    return m[-1].strip() if m else None


def extract_files(text: str) -> dict[str, str]:
    files = {}
    for path, body in _FILE.findall(text):
        m = _FENCE.match(body.strip())
        files[path.strip()] = (m.group(1) if m else body).rstrip() + "\n"
    return files


def static_issues(scene_js: str) -> list[str]:
    """Contract violations that can be seen without running the page."""
    issues = [f"scene.js uses {why}" for pat, why in FORBIDDEN if re.search(pat, scene_js)]
    issues += [msg for key, msg in REQUIRED if key not in scene_js]
    if "./post.js" not in scene_js:
        issues.append("scene.js does not use post.js (import { createPost } from './post.js')")
    return issues


class VideoAgent:
    """Interview -> production prompt -> scene.js -> load / fix loop, with a local model.

        llm = LocalLLM("qwen3.8:27b", num_ctx=65536)
        agent = VideoAgent(llm, videos_dir="threejs-videos")
        agent.interview("a 20 s fly-through of a neon wireframe valley")   # answers via input()
        project = agent.write_code()
        agent.check_and_fix()
    """

    def __init__(self, llm: LocalLLM, videos_dir: Path | str = "threejs-videos", *,
                 skill_path: Path | None = None, ask: Callable[[str], str] = input, echo: bool = True,
                 npm_bin: Path | str | None = None):
        self.llm, self.ask, self.echo, self.npm_bin = llm, ask, echo, npm_bin
        self.videos_dir = Path(videos_dir)
        self.skill_text = load_skill(skill_path)
        self.messages: list[dict] = [{"role": "system", "content": PREAMBLE + "\n\n" + skill_body(self.skill_text)}]
        self.prompt: str | None = None
        self.project_dir: Path | None = None
        self.title: str | None = None
        self.errors: list[str] = []

    # ------------------------------------------------------------------ chat
    def send(self, text: str, *, show: bool | None = None) -> str:
        """One turn: your message in, the model's answer out (streamed when show/echo is on)."""
        show = self.echo if show is None else show
        self.messages.append({"role": "user", "content": text})
        if show:
            print("\n--- model ---")
        reply = self.llm.chat(self.messages, on_text=None if not show else self._stream)
        if show:
            print()
        self.messages.append({"role": "assistant", "content": reply})
        return reply

    @staticmethod
    def _stream(chunk: str) -> None:
        print(chunk, end="", flush=True)

    def _quiet_progress(self):
        count = [0]

        def on_text(chunk: str):
            count[0] += len(chunk)
            if count[0] // 2000 != (count[0] - len(chunk)) // 2000:
                print(f"\r  writing code ... {count[0] // 1000} kB", end="", flush=True)
        return on_text

    # ------------------------------------------------------------------ steps 1 to 4
    def interview(self, idea: str, max_turns: int = 40) -> bool:
        """Steps 1-4 in a loop: the model asks, you answer (input box / terminal). Returns True once you approve
        the production prompt. Type 'go' to make it stop asking and write the prompt, 'quit' to stop."""
        reply = self.send(f"My rough idea for the video: {idea}")
        for _ in range(max_turns):
            prompt = extract_prompt(reply)
            if prompt:
                self.prompt = prompt
                ans = self.ask("\napprove with 'ok', or describe what to change ('quit' stops) > ").strip()
                if ans.lower() in {"ok", "approve", "approved", "yes", "y"}:
                    print("prompt approved")
                    return True
            else:
                ans = self.ask("\nyour answer ('go' = write the prompt now, 'quit' stops) > ").strip()
                if ans.lower() == "go":
                    ans = ("That is enough questions. Use the recommended option for everything still open and "
                           "write the production prompt now.")
            if ans.lower() in {"quit", "q", "exit"}:
                return False
            reply = self.send(ans or "Use the recommended options.")
        return False

    # ------------------------------------------------------------------ step 5
    def write_code(self, folder_name: str | None = None) -> Path:
        """Ask for scene.js and write the project folder. Returns its path."""
        if not self.prompt:
            raise RuntimeError("no approved prompt yet: run interview() first")
        print("\nwriting the code (this takes a while on a local model)")
        reply = self._ask_for_scene("APPROVED. Write the code now (step 5), following the CODE rules.")
        m = _PROJECT.search(reply)
        title_in_prompt = re.search(r'titled\s+"([^"]+)"', self.prompt)
        self.title = (m.group(2) if m and m.group(2) else None) or (title_in_prompt.group(1) if title_in_prompt else None) \
            or (m.group(1) if m else "video")
        name = slug(folder_name or (m.group(1) if m else self.title))
        folder = self.videos_dir / name
        if folder.exists() and folder != self.project_dir and (folder / "scene.js").exists():
            k = 2
            while (self.videos_dir / f"{name}-{k}").exists():
                k += 1
            folder = self.videos_dir / f"{name}-{k}"
        files = extract_files(reply)
        extra = {p: c for p, c in files.items() if p not in HARNESS_FILES | {"scene.js"} and ".." not in Path(p).parts}
        self.project_dir = write_project(folder, title=self.title, scene_js=files["scene.js"], prompt_md=self.prompt,
                                         extra_files=extra, skill_text=self.skill_text)
        print(f"\nwrote {self.project_dir}")
        self.save_transcript()
        return self.project_dir

    def _ask_for_scene(self, message: str) -> str:
        reply = self._send_quiet(message)
        for _ in range(2):
            if "scene.js" in extract_files(reply):
                break
            reply = self._send_quiet('Your answer had no complete <file path="scene.js"> ... </file> block. '
                                     "Send the complete scene.js now, in that block, with nothing left out.")
        else:
            raise RuntimeError("the model did not return a scene.js block; try again or use a larger num_ctx")
        self._compact_history()
        return reply

    def _send_quiet(self, text: str) -> str:
        self.messages.append({"role": "user", "content": text})
        reply = self.llm.chat(self.messages, on_text=self._quiet_progress())
        print()
        self.messages.append({"role": "assistant", "content": reply})
        return reply

    def _compact_history(self) -> None:
        """Keep only the newest scene.js in the conversation; older versions just fill the context window."""
        seen_latest = False
        for msg in reversed(self.messages):
            if msg["role"] != "assistant" or '<file path="scene.js">' not in msg["content"]:
                continue
            if seen_latest:
                msg["content"] = _FILE.sub(lambda m: f'<file path="{m.group(1)}">[older version omitted]</file>', msg["content"])
            seen_latest = True

    # ------------------------------------------------------------------ check / fix / revise
    def check(self) -> list[str]:
        """Static contract checks, then load the page in Chromium and render three frames. [] = fine."""
        if self.project_dir is None:
            raise RuntimeError("no project yet: run write_code() first")
        from .renderer import ThreejsRender
        issues = static_issues((self.project_dir / "scene.js").read_text(encoding="utf-8"))
        if issues:
            return issues
        ensure_node_deps(self.project_dir, npm_bin=self.npm_bin)
        r = ThreejsRender(self.project_dir, frame_timeout_s=120)
        try:
            return r.check_page()
        finally:
            r.close()

    def check_and_fix(self, max_rounds: int = 3) -> list[str]:
        """Check the project; send errors back to the model for a corrected scene.js, up to max_rounds times.
        Returns the remaining errors ([] = the page loads and renders)."""
        for round_ in range(max_rounds + 1):
            self.errors = self.check()
            if not self.errors:
                print("check: the page loads and renders")
                return []
            print(f"check: {len(self.errors)} problem(s):\n  " + "\n  ".join(e[:300] for e in self.errors))
            if round_ == max_rounds:
                break
            print(f"asking the model for a fix ({round_ + 1}/{max_rounds})")
            self._apply_scene(self._ask_for_scene(
                "The harness loaded the page and found these problems:\n" + "\n".join(f"- {e[:800]}" for e in self.errors)
                + "\nSend the complete corrected scene.js."))
        return self.errors

    def revise(self, request: str, max_fix_rounds: int = 2) -> list[str]:
        """A change request after the code exists ('make the sun bigger'); then check and fix again."""
        self._apply_scene(self._ask_for_scene(f"Change request: {request}\nSend the complete updated scene.js."))
        return self.check_and_fix(max_fix_rounds)

    def _apply_scene(self, reply: str) -> None:
        files = extract_files(reply)
        (self.project_dir / "scene.js").write_text(files["scene.js"], encoding="utf-8")
        for p, c in files.items():
            if p not in HARNESS_FILES | {"scene.js"} and ".." not in Path(p).parts:
                (self.project_dir / p).parent.mkdir(parents=True, exist_ok=True)
                (self.project_dir / p).write_text(c, encoding="utf-8")

    def save_transcript(self, path: Path | None = None) -> Path:
        """Save the conversation (without the long system prompt) next to the project, for later reference."""
        import json
        path = Path(path) if path else (self.project_dir or self.videos_dir) / "_chat.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": self.llm.model, "prompt": self.prompt, "messages": self.messages[1:]},
                                   indent=1, ensure_ascii=False), encoding="utf-8")
        return path

    def preview(self, times: list[float] | None = None, use_gpu: bool = False) -> list[Path]:
        """Render a few stills (JPEG) of the current project."""
        from .renderer import ThreejsRender
        r = ThreejsRender(self.project_dir, use_gpu=use_gpu, npm_bin=self.npm_bin)
        try:
            r.setup()
            times = times or [round(r.duration * f, 2) for f in (0.1, 0.4, 0.7, 0.95)]
            return r.render_stills(times, jpeg=True)
        finally:
            r.close()
