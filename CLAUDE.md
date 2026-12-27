# Working on this project

- Bot code: read `docs/bot/modules.md` first. It says which module answers what. Then read only the modules of your task.
- `docs/bot/trying-changes.md` has the swappable parts of the bot, `docs/bot/measures.md` the measures, `docs/bot/findings.md` what we learnt.
- Names say what a thing is or does, in full words. One name per thing. No code for old versions or old files.
- A new module gets its line in `docs/bot/modules.md`. Say a thing in one document and link to it from others.
- Hand work over in a few lines: what changed, what was checked, what is open. No file contents.
- Fast tests: `python -m pytest -q -m "not game"`. Tests marked `game` start the installed Dominions; `game_limit.py` allows only as many at once as the machine can take (`DOMINIONS_GAMES` overrides).
- Never put `out/` or `.claude/` into git. Never change the game's own folder or real saves.
