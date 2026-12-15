#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$PWD/.venv/bin:/opt/homebrew/bin:$PATH"
exec .venv/bin/python app.py "$@"
