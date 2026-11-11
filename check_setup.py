#!/usr/bin/env python3
"""Setup checker that also works before the package is installed.

    python check_setup.py                                  # Python, browser, Node.js, ffmpeg
    python check_setup.py threejs-videos/neon-valley       # + a project folder and one rendered test frame
    python check_setup.py --llm qwen3.8:27b                # + the local model for the agent notebook

After `pip install -e .` the same check is `three-cheeser check ...`.
"""
import sys
from pathlib import Path

try:
    from three_cheeser.check import main
except ImportError:                                  # not installed yet: use the source tree next to this file
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from three_cheeser.check import main

if __name__ == "__main__":
    sys.exit(main())
