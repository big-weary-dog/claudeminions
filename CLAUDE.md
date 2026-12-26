# Working on this project

- Bot code: read `docs/MODULES.md` first. It says which module answers what. Then read only the modules of your task.
- `docs/PLAYERS.md` has the parts of the brain and how to try one out, `docs/SCORES.md` the measures.
- Hand work over in a few lines: what changed, what was checked, what is open. No file contents.
- Fast tests: `python -m pytest -q -m "not game"`. Tests marked `game` start the installed Dominions, so no more than three at once.
- Never put `out/` or `.claude/` into git. Never change the game's own folder or real saves.
