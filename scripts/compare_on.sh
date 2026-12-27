#!/usr/bin/env bash
# Plays a whole comparison on another Linux computer over ssh and brings the results into out/expansion here.
#
#   scripts/compare_on.sh HOST ab --maps out/mapnuke/nuke_? --seeds 1 2 --tag bold --b plan=together --win top=1.0
#
# What follows HOST is given to measure_expansion.py (`ab` or `play`). The other computer gets this very commit, which has to be pushed, and
# the same maps and first turns; all are checked before the first game. It needs git, uv and a Dominions 6 of its own that was started once: nothing of the
# game is copied. RUN_WITH is put before the program there, for a job queue.
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "$*" >&2; exit 1; }
[ $# -ge 2 ] || fail "Use: scripts/compare_on.sh HOST ab --maps ... --tag ..."
host=$1; shift

maps=() tag="" at=""
for word in "$@"; do
    case $word in --*) at=$word ;; *) case $at in --maps) maps+=("${word%/}") ;; --tag) tag=$word ;; esac ;; esac
done
[ -n "$tag" ] || fail "Name the result with --tag."
[ ${#maps[@]} -gt 0 ] || fail "Name the maps with --maps."
for map in "${maps[@]}"; do case $map in out/*) [ -d "$map" ] || fail "There is no map $map." ;; *) fail "$map is not in out/." ;; esac; done

commit=$(git rev-parse HEAD)
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "There are changes that are not committed. The other computer would play without them."
git fetch -q
[ -n "$(git branch -r --contains "$commit")" ] || fail "Push first: the other computer gets the commit from there."

there=claudeminions-comparisons/${commit:0:12}
ssh "$host" bash -s -- "$there" "$commit" "$(git remote get-url origin)" <<'THERE'
set -euo pipefail
export PATH=$HOME/.local/bin:$PATH
[ -d "$1/.git" ] || git clone -q "$3" "$1"
cd "$1"
git fetch -q && git checkout -q --detach "$2"
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "Somebody changed the code in $1 there." >&2; exit 1; }
scripts/set_up_tree.sh
mkdir -p out/expansion
THERE

rsync -acR --delete "${maps[@]}" "$host:$there/"
sums="find $(printf '%q ' "${maps[@]}") -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum"
[ "$(bash -c "$sums")" = "$(ssh "$host" "cd $there && $sums")" ] || fail "The maps there are not the same as here."

# Each computer draws first turns of its own, with other homes. Those from here go there, and nothing there is overwritten.
turns=(--include=/out/ --include=/out/starts/)
for map in "${maps[@]}"; do turns+=("--include=/out/starts/$(basename "$map")_*.zip"); done
turns+=("--exclude=*")
mkdir -p out/starts
rsync -a --ignore-existing "${turns[@]}" ./ "$host:$there/"
other=$(rsync -acn --existing --out-format=%n "${turns[@]}" ./ "$host:$there/" | grep '\.zip$' || true)
[ -z "$other" ] || fail "These first turns are not the same there as here:" $other

ssh "$host" "cd $there && ${RUN_WITH:-} .venv/bin/python scripts/measure_expansion.py$(printf ' %q' "$@")" ||
    fail "It did not play to the end. What it has is on $host in $there/out/expansion."
mkdir -p out/expansion
rsync -a --include="$tag.json" --include="${tag}_[ab].json" --exclude='*' "$host:$there/out/expansion/" out/expansion/
rsync -a --ignore-existing "${turns[@]}" "$host:$there/" ./              # first turns that were drawn there, for the next comparison here
