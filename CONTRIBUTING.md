# Contributing

Follow the README setup, create a branch from the latest development baseline and keep each change focused. Explain the editing problem, expected output, macOS version, CPU architecture and FFmpeg version. Use generated examples instead of customer footage.

Run these checks in the project environment before opening a pull request.

```sh
.venv/bin/python -m pip install ruff==0.11.12
.venv/bin/ruff format --check .
.venv/bin/ruff check .
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -v
git diff --check
```

For UI changes also launch the window, import two generated videos, seek, switch clips, cancel a batch and inspect a finished file. Include observed results and any untested behavior. Add regression tests for time calculations or output safety. Keep FFmpeg argument lists shell-free and long jobs off the UI thread.

Review staged files with `git diff --cached --stat`. Exclude private paths, recordings, tokens, local models and build products. Contributions are submitted under the project MIT license. Document any new dependency and its license.
