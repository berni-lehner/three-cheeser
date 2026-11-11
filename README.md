# three-cheeser

Deterministic Three.js explainer videos, from a rough idea to an MP4:

1. **rough idea** → 2. **interview** (style, world, camera, timeline beats, post-processing) →
3. **production prompt** → 4. optional **refinement** → 5. **Three.js code** → 6. **MP4**

Steps 1 to 5 are done by the **three-cheeser skill**, either in Claude or with a **local model** through this
package. Step 6 is the **`three-cheeser render`** command (or the render notebook). Every frame is a pure function
of the time `t`, so a render is reproducible, resumable and identical on every machine. The look, post-processing
included, is defined in the project's code and rendered exactly as written.

| Part | Where | What it does |
|---|---|---|
| Skill | `skills/three-cheeser/SKILL.md` | Interview playbook, prompt structure, code rules, `post.js` (steps 1–5) |
| Package + CLI | `src/three_cheeser/` | `three-cheeser render / stills / check / create` |
| Render notebook | `render_threejs_video.ipynb` | Step 6 in Jupyter, for people who prefer notebooks over the CLI |
| Local-model notebook | `create_video_with_local_llm.ipynb` | Steps 1–5 with a local model (default `qwen3.8:27b` via Ollama), with you answering the interview |
| Setup checker | `check_setup.py` / `three-cheeser check` | Checks Python, browser, Node.js, ffmpeg (and a project or local model) before the first render |

```
three-cheeser/
├─ pyproject.toml                       ← the Python package (pip install -e .)
├─ README.md
├─ check_setup.py                       ← setup checker, works before installing
├─ render_threejs_video.ipynb           ← step 6 as a notebook
├─ create_video_with_local_llm.ipynb    ← steps 1–5 with a local model
├─ skills/three-cheeser/SKILL.md        ← the skill (single source of truth, also for post.js)
├─ src/three_cheeser/
│  ├─ cli.py          command line (three-cheeser ...)
│  ├─ renderer.py     ThreejsRender: project folder → frames → MP4
│  ├─ worker.py       AsyncWorker: Playwright on its own thread and event loop (Windows + Jupyter safe)
│  ├─ server.py       StaticServer: serves the project folder to the browser
│  ├─ ffmpeg.py       find ffmpeg, encode frames, read a video back
│  ├─ project.py      project templates, code fingerprint, npm install
│  ├─ node.py         finds npm/node, also when they are not on the PATH (nvm, fnm, volta, ...)
│  ├─ browsers.py     finds Playwright's browsers, also from Flatpak / Snap editors
│  ├─ skill.py        reads the skill and its post.js appendix
│  ├─ llm.py          LocalLLM: streaming client for Ollama / OpenAI-compatible servers
│  ├─ agent.py        VideoAgent: interview → prompt → scene.js → load-and-fix loop
│  └─ check.py        the setup checker
└─ threejs-videos/                      ← one folder per video project
   └─ neon-valley/  PROMPT.md, index.html, scene.js, post.js, package.json, assets/
```

---

## Setup from scratch

Works on Windows, macOS and Linux. Each step ends with a **Check**. On Windows use **PowerShell**; lines starting
with `#` are comments.

### 1. Python 3.10 or newer

```bash
python --version      # Windows
python3 --version     # macOS / Linux
```

If it is missing or older than 3.10:

| OS | Install |
|---|---|
| Windows | `winget install -e --id Python.Python.3.12`, or python.org (tick **"Add python.exe to PATH"**) |
| macOS | Homebrew (brew.sh), then `brew install python@3.12` |
| Ubuntu / Debian | `sudo apt update && sudo apt install -y python3 python3-venv python3-pip` |

Open a new terminal afterwards. **Check:** the version is 3.10 or newer.

> Windows: if `python` opens the Microsoft Store, use `py`, or switch off the two "python" entries under
> Settings → Apps → Advanced app settings → App execution aliases.

### 2. Get the repo and create a virtual environment inside it

```bash
git clone <your-repo-url> three-cheeser      # or unzip three-cheeser.zip
cd three-cheeser

# Windows (PowerShell)
py -m venv .venv
.venv\Scripts\Activate.ps1

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

The prompt now starts with `(.venv)`. **Activate it again in every new terminal.** A conda / mamba environment
works just as well: activate it instead and skip the venv commands.

> Windows: *"running scripts is disabled on this system"* →
> `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, then activate again.

**Check:** `python -c "import sys; print(sys.prefix)"` ends in `three-cheeser/.venv`.

### 3. Install the package and the browser

```bash
python -m pip install --upgrade pip
pip install -e ".[notebook]"                 # the package + JupyterLab; plain `pip install -e .` for CLI only
python -m playwright install chromium        # Linux: python -m playwright install --with-deps chromium
```

`-e` (editable) means changes in `src/` and in the skill take effect without reinstalling. The package brings
Playwright (browser remote control), tqdm (progress bars) and imageio-ffmpeg (a bundled ffmpeg).

**Check:** `three-cheeser --version` prints `three-cheeser 0.1.0`.

### 4. Node.js (for npm)

Each project loads three.js and postprocessing from its own `node_modules/`, so renders always use the exact
versions in its `package.json` and need no internet. npm (part of Node.js) downloads them once per project;
`three-cheeser render` runs `npm install` by itself when a package is missing.

| OS | Install |
|---|---|
| Windows | `winget install -e --id OpenJS.NodeJS.LTS` |
| macOS | `brew install node` |
| Ubuntu / Debian | `curl -fsSL https://deb.nodesource.com/setup_lts.x \| sudo -E bash -` then `sudo apt install -y nodejs` |

Open a new terminal, `cd` into the repo and activate the venv again.
**Check:** `node --version` prints v20 or newer, `npm --version` prints a version.

> Windows: *"npm.ps1 cannot be loaded"* → the execution-policy command from step 2, or use `npm.cmd`.

### 5. ffmpeg (optional)

The package uses `ffmpeg` from the PATH, else the copy bundled with imageio-ffmpeg. Install it system-wide only if
you want it elsewhere too (`winget install -e --id Gyan.FFmpeg`, `brew install ffmpeg`, `sudo apt install ffmpeg`).

### 6. Check everything

```bash
three-cheeser check                                   # Python, browser, Node.js, ffmpeg
three-cheeser check threejs-videos/neon-valley        # + a project: npm packages, page load, one test frame
```

(`python check_setup.py ...` does the same and works even before step 3.) Every `FAIL` line is followed by a `->`
line saying what to do; `WARN` lines don't block rendering. The project check renders
`threejs-videos/neon-valley/render/check_frame.png` and estimates the render time:

```
[OK  ] postprocessing in node_modules: 6.39.6 (package.json asks for 6.39.6)
[OK  ] Scene loads: window.__ready resolved in 0.6 s
[OK  ] post chain (post.js): core -> halo -> toneMapping -> hueSaturation -> chromaticAberration -> scanline -> vignette -> noise
[OK  ] Test frame rendered: .../render/check_frame.png  (x.x s/frame -> full clip ~N min)
```

### 7. Optional: a local model for steps 1–5

Only needed for `create_video_with_local_llm.ipynb` / `three-cheeser create`.

1. Install Ollama from ollama.com and start it (it runs in the background, port 11434).
2. Pull the model: `ollama pull qwen3.8:27b` (~17 GB, Q4_K_M; 24 GB VRAM recommended, 16 GB works with a
   smaller quantisation such as an IQ4_XS build).
3. **Check:** `three-cheeser check --llm qwen3.8:27b` shows `Ollama server` and `model qwen3.8:27b: pulled`.

Any other chat model works too (set `MODEL`); larger models follow the skill better. LM Studio, llama.cpp server
or vLLM work through `BACKEND = "openai"` and their host URL.

---

## Use

### A. Make a video with Claude (the skill)

Install `skills/three-cheeser/` as a skill (Claude: upload the folder as a zip under *Settings → Capabilities →
Skills*; Claude Code: copy it to `~/.claude/skills/three-cheeser/`). Then ask Claude for a video. It interviews
you, writes the production prompt and, after your approval, the project folder. Unzip it into `threejs-videos/`
and render (C).

### B. Make a video with a local model

```bash
jupyter lab            # open create_video_with_local_llm.ipynb, set IDEA in the config cell, run the cells
# or, in the terminal:
three-cheeser create "a 20 s fly-through of a neon wireframe valley" --model qwen3.8:27b
```

The model asks its questions in numbered rounds with lettered options (recommended first). Answer briefly
(`1a 2b 3: slower camera`), type `go` to get the prompt with the recommended options, `ok` to approve it. The
model then writes `scene.js`; the package adds `index.html`, `package.json` and `post.js`, loads the page in
Chromium and sends every error back to the model until the scene loads. The notebook then shows stills and takes
change requests in plain words. The conversation is saved as `_chat.json` in the project folder.

### C. Render a project to MP4 (step 6)

```bash
three-cheeser render threejs-videos/neon-valley                       # output: threejs-videos/neon-valley/render/
three-cheeser render threejs-videos/neon-valley -o D:/renders/neon    # another output folder
three-cheeser render threejs-videos/neon-valley --gpu                 # host GPU: much faster on a desktop
three-cheeser stills threejs-videos/neon-valley --times 1,10,19       # a few frames to check first
```

| Option | Meaning |
|---|---|
| `-o, --output DIR` | frames, stills and the video go here (default `PROJECT/render`) |
| `--gpu` | use the graphics card instead of software WebGL (SwiftShader, 3–8 s/frame at 1080p) |
| `--frames START:END` | render only part of the clip (end exclusive), e.g. for a test |
| `--fps`, `--duration`, `--width`, `--height` | override `window.__meta` |
| `--crf 16`, `--preset slow` | x264 quality and speed |
| `--no-resume` | render every frame again |
| `--delete-frames` | delete the PNG frames after a successful encode |
| `--headed`, `--timeout`, `--no-npm` | show the browser, per-frame timeout, don't run npm install |

Rendering resumes where it stopped: interrupt it any time and run the same command again. Frames are reused only
while the project code is unchanged; after an edit to `index.html`, a `.js` file, `package.json` or `assets/`, the
old frames are deleted and the clip is rendered again, so the video always shows what the code defines.

The **render notebook** does the same in Jupyter: set `PROJECT_DIR` in its configuration cell and run
*Setup → Stills → Render frames → Encode → Check*.

### From Python

```python
from three_cheeser import ThreejsRender

with ThreejsRender("threejs-videos/neon-valley", use_gpu=True) as r:
    r.render_frames()
    video = r.encode()
    print(r.verify(video))
```

---

## A project folder

```
neon-valley/
├─ PROMPT.md       the approved production prompt (the spec the code is checked against)
├─ index.html      import map → ./node_modules/three, three/addons, postprocessing
├─ scene.js        the whole piece, including its post chain (const POST = [...])
├─ post.js         post-processing engine (pmndrs postprocessing), copied from the skill
├─ package.json    three 0.186.1, postprocessing 6.39.6
└─ assets/         optional local data, LUTs, fonts (never fetched from the network)
```

Render contract: `window.__meta = {title, width, height, fps, duration}`, `window.__ready` (a Promise that
resolves when everything is loaded) and `window.renderFrame(t)` (synchronous, a pure function of `t`).

### Preview a scene in your browser

```bash
cd threejs-videos/neon-valley
python -m http.server 8000
```

Open <http://localhost:8000/index.html?t=6> (`?t=6` shows the frame at 6 s). The page is 1920×1080, so zoom out.
If it stays black, press F12 and read the Console. Stop with Ctrl+C.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `three-cheeser` not found | Activate the venv (step 2), or use `python -m three_cheeser ...` |
| `python` opens the Microsoft Store (Windows) | Use `py`, or switch off the App execution aliases (step 1) |
| *running scripts is disabled* / *npm.ps1 cannot be loaded* | `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, or `npm.cmd` |
| `Executable doesn't exist ... chrome-headless-shell` | `python -m playwright install chromium` (after every Playwright upgrade too) |
| Works with the CLI, but the notebook says `Executable doesn't exist at ~/.var/app/.../ms-playwright/...` | The editor is a Flatpak (or Snap) app and gives the kernel its own cache folder. three-cheeser now uses the browsers in `~/.cache/ms-playwright` by itself; if none are there, run `python -m playwright install chromium` in a terminal. If Chromium still won't start inside the sandbox, start `jupyter lab` from a terminal or use the CLI |
| Chromium fails on Linux with a missing `lib...so` | `python -m playwright install --with-deps chromium` |
| `npm not found` in a notebook although `npm` works in a terminal | Jupyter didn't read your shell's PATH (typical for nvm / fnm / volta). three-cheeser searches the usual install folders by itself; if it still fails, set `NPM_BIN` in the config cell to the output of `which npm` (CLI: `--npm PATH`, or the `THREE_CHEESER_NPM` environment variable) |
| `npm install` fails behind a proxy | `npm config set proxy http://proxy:port` and `npm config set https-proxy http://proxy:port` |
| `page did not get ready: ...` | The message is the browser error; preview the page and read the Console |
| `No module named 'three_cheeser'` in a notebook | The kernel runs a Python where the package isn't installed. Either select the `.venv` kernel, or install into the kernel's own environment: run `%pip install -e .` in a notebook cell (the notebook folder is the repo root), then `!python -m playwright install chromium`, then restart the kernel. Opened from the repo root, the notebooks also fall back to `src/` |
| `No module named 'playwright'` (or `tqdm`, `imageio_ffmpeg`) | Same cause: `%pip install -e .` in a notebook cell, then restart the kernel |
| Rendering is very slow | Expected with software WebGL; use `--gpu` (notebook: `USE_GPU = True`), or 30 fps in the prompt |
| `Ollama server ... not reachable` | Start Ollama; check `HOST`; for LM Studio use `BACKEND = "openai"` and its port |
| `[warning] ... context tokens used` | Raise `NUM_CTX` (e.g. 65536) if the GPU has the memory; Ollama silently drops old text otherwise |
| The model returns no `scene.js` block | Rerun the code cell; set `THINK = False` or a larger `NUM_CTX`; try a larger model |

## Keeping things up to date

```bash
git pull                                   # or unzip a newer version over the repo
pip install -e ".[notebook]"               # picks up new dependencies
pip install -U playwright && python -m playwright install chromium
```

Each project keeps its pinned three.js and postprocessing versions until you change its `package.json`.

## Development

- The skill is the single source of truth for the interview, the code rules and `post.js`: the package reads
  `skills/three-cheeser/SKILL.md` (a normal install ships a copy inside the package) and writes `post.js` from its
  appendix into every new project.
