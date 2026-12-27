"""Command line: ``python -m claudeminions <command>``. Run with no command to open the app."""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from dataclasses import MISSING, fields
from pathlib import Path

from .map_maker.app import engine, sharing
from .map_maker.world import registry
from .map_maker.world.config import ConfigError, MapConfig
from .map_maker.world.model import World
from .map_maker.world.registry import UnknownEntry

DEFAULT_PORT = 7666


def say(text: str = "") -> None:
    print(text, flush=True)


def add_config_flags(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("world settings (see 'plugins' for landforms, themes and styles)")
    p.add_argument("--config", type=Path, metavar="FILE", help="start from settings saved by the app")
    p.add_argument("--code", help="start from a share code")
    for f in fields(MapConfig):
        flag, text = "--" + f.name.replace("_", "-"), f.metadata.get("help") or f.metadata["label"]
        default = f.default if f.default is not MISSING else f.default_factory()
        text = text.replace("%", "%%")
        if isinstance(default, bool):
            g.add_argument(flag, dest=f"cfg_{f.name}", action=argparse.BooleanOptionalAction, default=None, help=text)
        elif isinstance(default, list):
            g.add_argument(flag, dest=f"cfg_{f.name}", help=text, metavar="NAME,NAME" if f.metadata.get("choices") else "ID,ID",
                           type=(lambda s: [x.strip() for x in s.split(",") if x.strip()]) if f.metadata.get("choices")
                           else (lambda s: [int(x) for x in s.split(",") if x]))
        elif isinstance(default, dict):
            g.add_argument(flag, dest=f"cfg_{f.name}", type=json.loads, metavar="JSON", help=text)
        else:
            g.add_argument(flag, dest=f"cfg_{f.name}", type=type(default), metavar=type(default).__name__.upper(), help=text)


def config_from(args: argparse.Namespace) -> MapConfig:
    base = sharing.read_settings(args.code).to_dict() if args.code else {}
    if args.config:
        try:
            base = json.loads(args.config.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise ConfigError(f"{args.config} is not valid JSON: {exc}") from None
        if not isinstance(base, dict):
            raise ConfigError(f"{args.config} does not hold a set of settings")
    given = {k[4:]: v for k, v in vars(args).items() if k.startswith("cfg_") and v is not None}
    return MapConfig.from_dict({**base, **given}).validate()


def forge(config: MapConfig, quiet: bool = False) -> World:
    last = [""]

    def progress(_: float, text: str) -> None:
        if text and text != last[0] and not quiet:
            last[0] = text
            say(f"  {text}")
    return engine.forge(config, progress)


def summary(world: World, full: bool = False) -> None:
    r = engine.report(world)
    say(f"{world.name} (seed {world.config.seed}): balance {r['balance']:.0f}, interest {r['interest']:.0f}")
    for text in r["hard_failures"]:
        say(f"  PROBLEM  {text}")
    if r.get("worst_player"):
        say(f"  {r['worst_player']['reason']}")
    if full:
        for m in sorted(r["metrics"], key=lambda m: (m["axis"], m["score"])):
            say(f"  {m['score'] * 100:3.0f}  {m['label']}: {m['detail']}")
    for text in world.notes:
        say(f"  Note: {text}")


# -- commands ------------------------------------------------------------------
def cmd_app(args) -> int:
    from .map_maker.app.server import open_server

    server = open_server(args.port)
    say(f"The map maker is running at {server.url}")
    say("Leave this window open while you use it. Close it, or press Ctrl+C, to stop.")
    if not args.no_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        say("Stopped.")
    finally:
        server.server_close()
    return 0


def cmd_make_map(args) -> int:
    config = config_from(args)
    if args.surprise:
        given = {k[4:] for k, v in vars(args).items() if k.startswith("cfg_") and v is not None}
        config = engine.surprise(config, given)
    world = forge(config)
    summary(world)
    if args.install:
        say(f"Installed to {engine.install(world)}")
    if args.poster:
        args.poster.write_bytes(engine.poster(world, 0, False, True))
        say(f"Poster saved to {args.poster}")
    if args.out or not (args.install or args.poster):
        out = args.out or Path("out")
        out.mkdir(parents=True, exist_ok=True)
        folder = engine.export(world, out)
        (folder.parent / f"{folder.name}.settings.json").write_text(world.config.to_json(), encoding="utf-8")
        say(f"Written to {folder}")
    use = engine.game_settings(world)
    say(f"Share code: {sharing.share_code(world.config)}")
    say(f"In the game: Create World, Loaded map. Set thrones to {use['thrones']} and ascension points to {use['points']}. "
        "If it offers an Underground Layout, choose None.")
    return 1 if engine.report(world)["hard_failures"] else 0


def cmd_batch(args) -> int:
    config = config_from(args)
    rows = []
    for k in range(args.count):
        world = forge(config.replace(seed=config.seed + k), quiet=True)
        r = engine.report(world)
        rows.append({"seed": config.seed + k, "name": world.name, "balance": r["balance"], "interest": r["interest"],
                     "problems": len(r["hard_failures"])})
        say(f"{rows[-1]['seed']:>10}  balance {r['balance']:5.1f}  interest {r['interest']:5.1f}  "
            f"problems {rows[-1]['problems']}  {world.name}")
    best = max(rows, key=lambda r: (-r["problems"], 0.65 * r["balance"] + 0.35 * r["interest"]))
    say(f"Best: seed {best['seed']}, {best['name']}")
    if args.out:
        args.out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0


def cmd_evaluate(args) -> int:
    world = forge(config_from(args), quiet=args.json)
    if args.json:
        say(json.dumps(engine.report(world), indent=2))
    else:
        summary(world, full=True)
    return 1 if engine.report(world)["hard_failures"] else 0


def cmd_lint(args) -> int:
    if not args.folder.exists():
        raise FileNotFoundError(f"There is no {args.folder}.")
    issues = engine.lint(args.folder)
    for i in issues:
        say(str(i))
    say("No problems found." if not issues else f"{len(issues)} found.")
    return 1 if any(i.severity == "error" for i in issues) else 0


def cmd_check_game(args) -> int:
    info = engine.game_info()
    say(info["detail"])
    if not info["found"]:
        return 1
    world = forge(config_from(args))
    say("Dominions 6 will play two turns on this map, without opening its window. This can take a few minutes.")
    result = engine.check_in_game(world)
    say(("Accepted: " if result["ok"] else "Not confirmed: ") + result["message"])
    for text in [*result["steps"], *result["warnings"]]:
        say(f"  {text}")
    return 0 if result["ok"] else 1


def cmd_adventure(args) -> int:
    from .text_adventure.server import serve
    from .dominions.hosted_game import MatchError

    try:
        serve(args.port, args.map, args.games, not args.no_browser)
    except MatchError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 0


def cmd_plugins(args) -> int:
    names = engine.boot()
    say("Plugins: " + (", ".join(names) or "none"))
    for kind in ("landforms", "layouts", "themes", "styles", "realms", "stages"):
        say(f"\n{kind.title()}")
        for i in getattr(registry, kind).describe():
            say(f"  {i['name']:<16} {i.get('help', '')}")
    say("\nMetrics\n  " + ", ".join(registry.metrics.names()))
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="claudeminions", description="Maps for Dominions 6, and a text adventure in them.")
    sub = p.add_subparsers(dest="command")
    a = sub.add_parser("app", help="open the app in your browser (the default)")
    a.add_argument("--port", type=int, default=DEFAULT_PORT)
    a.add_argument("--no-browser", action="store_true")
    a.set_defaults(run=cmd_app)
    a = sub.add_parser("adventure", help="play Dominions 6 as a text adventure in your browser")
    a.add_argument("--map", type=Path, help="a map folder this map maker exported; without one it makes a world for four")
    a.add_argument("--games", type=Path, default=Path("out/adventures"), help="where your tales are kept")
    a.add_argument("--port", type=int, default=8770)
    a.add_argument("--no-browser", action="store_true")
    a.set_defaults(run=cmd_adventure)
    for name, text, run in (("make-map", "make a map and write its game files", cmd_make_map),
                            ("batch", "score many seeds and name the best", cmd_batch),
                            ("evaluate", "print the full verdict on one world", cmd_evaluate),
                            ("check-game", "load a map in the real game without its window", cmd_check_game)):
        c = sub.add_parser(name, help=text)
        c.set_defaults(run=run)
        if run is cmd_make_map:
            c.add_argument("--out", type=Path, help="folder to write into (default: out)")
            c.add_argument("--install", action="store_true", help="put it in the game's maps folder")
            c.add_argument("--poster", type=Path, metavar="FILE.png", help="save a picture to share")
            c.add_argument("--surprise", action="store_true", help="roll every setting you did not give")
        if run is cmd_batch:
            c.add_argument("--count", type=int, default=10)
            c.add_argument("--out", type=Path, help="also save the scores as JSON")
        if run is cmd_evaluate:
            c.add_argument("--json", action="store_true")
        add_config_flags(c)
    l = sub.add_parser("lint", help="check an exported map folder for mistakes")
    l.add_argument("folder", type=Path)
    l.set_defaults(run=cmd_lint)
    sub.add_parser("plugins", help="list everything you can choose from").set_defaults(run=cmd_plugins)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = parser().parse_args(sys.argv[1:] if argv is None else argv)
    if args.command is None:
        args = parser().parse_args(["app"])
    try:
        engine.boot()
        return args.run(args)
    except (ConfigError, UnknownEntry, engine.PartMissing, OSError, *engine.user_errors()) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 130
