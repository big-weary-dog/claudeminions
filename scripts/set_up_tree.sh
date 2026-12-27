#!/usr/bin/env bash
# Makes a fresh checkout ready on Linux: Python packages, and copies of the main checkout's test maps and accepted gods.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || uv venv -q --python /usr/bin/python3 .venv
uv pip install -q -p .venv -e ".[dev]"
main=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
if [ "$main" != "$PWD" ]; then
    mkdir -p out
    for part in bench Forge_Test starts gods.json; do
        if [ -e "$main/out/$part" ] && [ ! -e "out/$part" ]; then cp -r "$main/out/$part" out/; fi
    done
fi
