#!/usr/bin/env bash
# The tests that a change against origin/main can reach. --all runs everything, the real game included.
set -euo pipefail
cd "$(dirname "$0")/.."
export OPENBLAS_NUM_THREADS=1
test_with() { .venv/bin/python -m pytest -q -n "$1" --tb=short "${@:2}"; }
if [ "${1:-}" = --all ]; then
    failed=0
    test_with 8 -m "not game" tests || failed=1
    test_with 5 -m game tests || failed=1
    exit $failed
fi
changed=$(git diff --name-only "$(git merge-base origin/main HEAD)")
skip=()
grep -qE '^(claudeminions/(map_maker|dominions)/|plugins/|tests/map_maker/|tests/conftest|pyproject|scripts/gate)' <<<"$changed" || skip+=(--ignore=tests/map_maker)
grep -qE '^(claudeminions/bot_lab/|tests/bot_lab/|tests/conftest|scripts/tune_bot|pyproject|scripts/gate)' <<<"$changed" || skip+=(--deselect tests/bot_lab/test_tuning.py)
test_with 8 -m "not game" tests "${skip[@]}"
