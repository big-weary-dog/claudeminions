"""A game that is played one turn at a time and kept in a folder, so a person, a script or a language model
can take as long as they like between turns, or stop and come back.

    match = Match.create("out/mygame", "out/Forge_Test", seats=[60])
    view = match.view()             # what the player knows, and the orders being written
    view.orders.offer_peace(80)
    match.save(view)                # keeps the orders, the turn is not over yet
    result = match.host()           # the game carries everything out
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..ai_wars.play import AI_LEVELS, _seat, last_words, plane_files, read_links
from ..battles import battle_ledger
from ..battles.battle_log import Battle, read_battles
from ..battles.battle_recorder import watching
from ..battles.recorded_film import attach
from ..bot.bot_player import Bot
from ..map_maker.world import land_value
from . import fixed_dice, game_tables, pretender, run_game
from .constants import CAVE_WALL, SEA
from .month_view import View
from .order_codes import PREACH
from .order_file import OrderError, OrderFile

SAVE = "claudeplayer"
RECORD = "record.npz"                   # where everyone stood in the last month's battles
BLOWS = "blows_{:03}.json.gz"           # every blow of a month's battles, by the month whose orders led to them: see battle_recorder.Blows
CHEAT = re.compile(r"^(.+ had an unexplainable increase of wealth.*|.*(?:has cheated|casting too cheaply|that was not forged).*)$", re.M)
BAD_GOD = re.compile(r"God that is too powerful|FG bad m")
TRIES = 24                                  # times to offer the game other gods
HOSTINGS = 3                                # how often to try a month that the game stops in
ENDED = "Game Over!"


class MatchError(RuntimeError):
    """The game could not be started, opened or hosted."""


@dataclass
class Hosted:
    """What came of one month."""
    turn: int                               # the month that begins now
    seconds: float
    battles: list[Battle] = field(default_factory=list)
    refused: dict[int, list[str]] = field(default_factory=dict)     # nation -> orders the game turned down
    cheat: list[str] = field(default_factory=list)
    ended: str = ""
    everywhere: list[Battle] = field(default_factory=list, repr=False)      # with the battles of the scripted rivals
    log: str = field(default="", repr=False)
    gaps: list[dict] = field(default_factory=list)          # rivals whose turn could not be read, so they gave no orders


def write_whole(file: Path, text: str) -> None:
    """Write beside the file and put it in its place in one step, so that a crash while writing leaves the old one."""
    new = file.with_name(file.name + ".new")
    new.write_text(text, "utf-8")
    os.replace(new, file)


def lost_pictures(world: Path) -> list[str]:
    """Pictures that the planes of a map name and that are not in its folder. The game hosts such a map without a word, but without the
    lands of that plane, and with its ground laid over the main one."""
    named = [name for f in plane_files(world) for name in re.findall(r"^#(?:winter)?imagefile +(.+?) *$", f.read_text("latin-1"), re.M)]
    return [name for name in named if not (Path(world) / name.strip('"')).exists()]


@dataclass
class Ground:
    """The map as every player sees it."""
    names: dict[int, str]
    links: dict[int, list[int]]
    blocked: set[int]
    borders: dict[frozenset, int]
    starts: int
    terrain: dict[int, int]                 # the kind of ground, as the bits of a map file

    @classmethod
    def read(cls, folder: Path) -> "Ground":
        texts = [f.read_text("latin-1") for f in plane_files(folder)]
        _, names, links = read_links(texts)
        blocked, borders, terrain, base = set(), {}, {}, 0
        for text in texts:
            lands = [(int(a), int(b)) for a, b in re.findall(r"^#terrain (\d+) (\d+)", text, re.M)]
            blocked |= {base + n for n, mask in lands if mask & (SEA | CAVE_WALL)}
            terrain |= {base + n: mask for n, mask in lands}
            borders |= {frozenset((base + int(a), base + int(b))): int(kind)
                        for a, b, kind in re.findall(r"^#neighbourspec (\d+) (\d+) (\d+)", text, re.M)}
            base += max(n for n, _ in lands)
        return cls(names, links, blocked, borders, len(run_game.start_lands(texts[0])), terrain)


class Match:
    dice = ""                                  # a name for the game's dice in the months to come: see fixed_dice.py

    def __init__(self, folder: Path, about: dict):
        self.folder, self.about = Path(folder), about
        self.seats: list[int] = about["seats"]
        self.save_folder = self.folder / "savedgames" / SAVE
        self.ground = Ground.read(self.folder / "maps" / about["map"])
        self.kinds: dict[int, str] = {}         # names of unit types met in logs
        self.log = ""                           # of the last thing the game did

    # starting and opening

    @classmethod
    def create(cls, folder: str | Path, map_dir: str | Path, seats: list[int] | None = None, level: str = "normal",
               goal: str = "conquest", scores: bool = False, timeout: float = 120,
               bots: list[str | None] | None = None, seed: int = 0, god: str | None = None, diplomacy: bool = True,
               gods: dict[int, tuple[int, pretender.Build]] | None = None, foes: list[int] | None = None) -> "Match":
        """Start a new game. *seats* are nations we give orders for (Middle Age Ulm if none are named). The game's own
        computer players take the other starts, except where *bots* names a temperament from decisions/temperament.py. *goal* is "conquest" or "thrones". *folder* must be new or empty.
        The nation whose god you saved keeps that god, and the others get an awake one. With *god*, a name from `pretender.GODS`, all seats get that one.
        *gods* gives nations a god of your own design, as (number of his form, build), whatever the others get. Without a `cold` of his own he has the climate his nation likes, as far as his form allows. One that no player could have is a MatchError.
        *foes* are the nations of the game's own players, in place of the first ones of the era.
        Without *diplomacy* there is no peace to end first: whoever meets fights."""
        folder, source = Path(folder).resolve(), Path(map_dir)
        if folder.exists() and any(folder.iterdir()):
            raise MatchError(f"{folder} already has something in it. Choose a new folder.")
        if level not in AI_LEVELS or goal not in ("conquest", "thrones"):
            raise MatchError(f"The level is one of {', '.join(AI_LEVELS)} and the goal is conquest or thrones.")
        saved = _seat()
        if saved is None:
            raise MatchError("Make and save one Middle Age Ulm pretender in the game's own menu first.")
        file, _, _, own = saved
        seats = list(seats or [own])
        try:
            eras = {game_tables.nation(n).era for n in seats}
        except game_tables.DataError as exc:
            raise MatchError(str(exc)) from None
        if len(eras) != 1 or len(set(seats)) != len(seats):
            raise MatchError("All nations have to be different ones of the same era.")
        era = eras.pop()
        if missing := lost_pictures(source):
            raise MatchError(f"The map names pictures that are not there: {', '.join(missing)}. The game would mix up its lands.")
        starts = Ground.read(source).starts
        if len(seats) > starts:
            raise MatchError(f"The map has room for {starts} players.")
        if strangers := set(gods or {}) - set(seats):
            raise MatchError(f"There are gods for nations that do not play: {', '.join(map(str, sorted(strangers)))}.")
        gods = {n: (form, pretender.replace(build, cold=pretender.nearest_climate(n, game_tables.kind(form))) if build.cold is None else build) for n, (form, build) in (gods or {}).items()}
        if wrong := [f"{game_tables.nation(n).name}: {fault}" for n, (form, build) in gods.items() for fault in pretender.faults(n, game_tables.kind(form), build)]:
            raise MatchError(f"No player could choose these gods: {'; '.join(wrong)}.")
        mine, offers = file.read_bytes(), {n: pretender.Offer(n, not god and n == own, god or "awake") for n in seats if n not in gods}
        foes = list(foes or []) or [n for n, row in sorted(land_value.nations().items())
                if row.get("era") == era and row.get("home", "land") == "land" and n not in seats][:starts - len(seats)]
        minds = {}
        for i, (n, temper) in enumerate(zip(list(foes), bots or [])):
            if temper:
                minds[str(n)] = Bot(temper, seed * 100 + i).save()
                foes.remove(n)
        people = list(seats)
        names = dict(zip(map(int, minds), random.Random(seed).sample(pretender.NAMES, len(minds))))
        seats += map(int, minds)
        offers |= {int(n): pretender.Offer(int(n)) for n in minds}
        folder.mkdir(parents=True, exist_ok=True)
        run_game.make_profile(folder)
        shutil.copytree(source, folder / "maps" / source.name)
        for _ in range(TRIES):
            save = folder / "savedgames" / SAVE
            save.mkdir()
            asked = not all(o.settled for o in offers.values())
            for n in seats:
                (save / pretender.file_name(n)).write_bytes(
                    pretender.reseat(mine, n, game_tables.kind(gods[n][0]), build=gods[n][1]) if n in gods else offers[n].god(mine, names.get(n, "")))
            args = ["-d", "-d", "--nomods", "--era", str(era), "--mapfile", f"{source.name}.map",
                    *[a for n in foes for a in (f"--{AI_LEVELS[level]}", str(n))], "--nonewai",
                    *(["--conqall"] if goal == "conquest" else []), *(["--scoregraphs"] if scores else []), *([] if diplomacy else ["--nodiplo"])]
            run = run_game.run_game([*args, "--newgame", SAVE], folder, timeout)
            stage, reason = run_game.diagnose(run.text, (save / "ftherlnd").exists())
            if stage != "created":
                raise MatchError(f"The game could not start on this map: {reason}")
            # the game names a nation whose god breaks its rules: offer it another god
            bad = [n for n in seats if re.search(re.escape(game_tables.nation(n).name) + r" has a God that is too powerful", run.text)
                   or re.search(rf"FG bad m \d+ \(player {n},", run.text)]
            if refused := [f"{game_tables.nation(n).name}: {game_tables.kind(gods[n][0]).name}, {gods[n][1]}" for n in bad if n in gods]:
                raise MatchError(f"The game refused these gods: {'; '.join(refused)}. They cost too much, their magic does not pay for their blessing, "
                                 "or the nation may not have that form.")
            if not bad and not asked:
                pretender.remember(list(offers.values()))
                match = cls(folder, {"map": source.name, "seats": people, "level": level, "goal": goal, "rivals": foes, "bots": minds})
                match.log = run.log
                missing = [game_tables.nation(n).name for n in seats if not match.turn_file(n).exists()]
                if missing:
                    raise MatchError(f"The game made no turn for {', '.join(missing)}.")
                # everyone's first commanders stand in the capital
                match.about["homes"] = {str(n): match.view(n).orders.leaders_land for n in seats}
                match._remember()
                return match
            shutil.rmtree(save)                              # made by us a moment ago
            for n, offer in offers.items():
                if n in bad or not offer.settled:
                    offer.hear(n not in bad)
                if not offer.forms:
                    raise MatchError(f"The game accepted no god for {game_tables.nation(n).name}.")
        raise MatchError("The game accepted none of the gods we offered.")

    @classmethod
    def open(cls, folder: str | Path) -> "Match":
        about = Path(folder) / "match.json"
        if not about.exists():
            raise MatchError(f"There is no game in {folder}.")
        return cls(Path(folder).resolve(), json.loads(about.read_text("utf-8")))

    # playing

    def turn_file(self, nation: int | None = None) -> Path:
        return self.save_folder / Path(pretender.file_name(nation or self.seats[0])).with_suffix(".trn")

    def order_file(self, nation: int | None = None) -> Path:
        return self.save_folder / pretender.file_name(nation or self.seats[0])

    def view(self, nation: int | None = None) -> View:
        """What this player knows. Orders saved earlier this month are still there. An OrderError if the player was wiped out."""
        if not self.turn_file(nation).exists():
            raise OrderError("There is no turn for this player any more: the nation was wiped out.")
        g = self.ground
        view = View(self.turn_file(nation), g.links, g.blocked, g.names, g.borders, g.terrain)
        view.silent = set(self.about.get("silent", []))
        view.home = self.about.get("homes", {}).get(str(view.orders.nation), 0)
        forests, view.orders = view.orders.forests, self._saved(view.orders)
        view.orders.forests = forests
        return view

    def _saved(self, blank: OrderFile) -> OrderFile:
        """The orders this player saved earlier this month, or *blank* if there are none."""
        file = self.order_file(blank.nation)
        return OrderFile.read(file) if file.exists() and self.about.get("saved", {}).get(str(blank.nation)) == blank.turn else blank

    def save(self, view: View) -> None:
        """Write the orders. They can still be changed until the turn is hosted."""
        view.orders.write(self.order_file(view.orders.nation))
        self.about.setdefault("saved", {})[str(view.orders.nation)] = view.orders.turn
        self._remember()

    def _remember(self) -> None:
        write_whole(self.folder / "match.json", json.dumps(self.about, indent=1))

    def host(self, timeout: float = 120, replays: bool = True) -> Hosted:
        """End the month: the game checks every player's orders and carries them out. Without *replays* battles are not filmed,
        which makes a month with many of them several times faster."""
        given = {n: self._saved(OrderFile.from_turn(self.turn_file(n))) for n in self.seats if self.turn_file(n).exists()}      # not of those wiped out
        if not given:
            raise MatchError("Nobody is left to play: every player was wiped out.")
        turn = next(iter(given.values())).turn
        given |= {n: v.orders for n, v in self._bots(turn).items()}
        for orders in given.values():
            orders.write(self.order_file(orders.nation))
        state = self.save_folder / "ftherlnd"          # the whole game; a player's own file goes with the player
        before = state.read_bytes()
        kept = {f: f.read_bytes() for f in self.save_folder.iterdir() if f.is_file()}
        for tries in range(HOSTINGS):                   # a random event of the game's own can stop it: the same month then passes the next time
            reel: list = []
            told: list = []
            run = run_game.run_game(["-d", "--nomods", "--nonewai", "--host", SAVE], self.folder, timeout, watch=watching(reel, told, films=replays),
                                    more=fixed_dice.env(self.dice, turn, tries, self.folder))
            if ENDED in run.log or run.code == 0 and state.read_bytes() != before:
                break
            for f, data in kept.items():
                f.write_bytes(data)
        self.log = run.log
        (self.folder / RECORD).unlink(missing_ok=True)          # of the month before
        if reel:
            reel[0].save(self.folder / RECORD)
        (self.folder / BLOWS.format(turn)).unlink(missing_ok=True)      # of the same month, hosted before
        if told:
            told[0].save(self.folder / BLOWS.format(turn))
        out = Hosted(turn + 1, round(run.seconds, 1), cheat=[m[0].strip() for m in CHEAT.finditer(run.log)], log=run.log, gaps=self.gaps)
        if self.gaps:
            self.about.setdefault("gaps", []).extend(self.gaps)
        if run.code != 0 or state.read_bytes() == before or ENDED in run.log:
            out.ended = "The game is over." if ENDED in run.log else f"The game stopped: {last_words(run)}"
            return out
        found: dict[int, Battle] = {}                           # by its place in the log: a land can see two battles in a month
        for n, orders in given.items():
            ours = {(c.name, str(c.unit.province)) for c in orders.commanders}
            out.refused[n] = re.findall(r"illegal (?:unit|com): .+", run.log) + [
                m[0] for m in re.finditer(r"\*\*\* (\S+) the .+ has an invalid host_order \d+ \(lnr (\d+).+", run.log)
                if (m[1], m[2]) in ours]
            for name, kind in re.findall(rf"\*\*\* (\S+) the (.+) has an invalid host_order {PREACH} ", run.log):
                self.about["silent"] = sorted({*self.about.get("silent", []), *(c.unit.kind for c in orders.commanders
                                               if c.name == name and game_tables.kind(c.unit.kind).name == kind)})
            if not self.turn_file(n).exists():                  # wiped out this month
                continue
            for i, b in enumerate(read_battles(run.log, self.ground.names, self.turn_file(n).read_bytes(), self.kinds)):
                if n in b.sides:
                    found.setdefault(i, b)
        seen = [found[i] for i in sorted(found)]
        if replays:
            attach(seen, reel[0] if reel else None)
        battle_ledger.attach(seen, told[0] if told else None)
        out.everywhere = seen
        out.battles = [b for b in seen if set(b.sides) & set(self.seats)]
        for n, mind in self.minds.items():
            mind.learn(n, seen)
            self.about["bots"][str(n)] = mind.save()
        self._remember()
        return out

    def _bots(self, turn: int) -> dict[int, View]:
        """Let the scripted rivals give their orders. Those who are gone (no lands) are left out. One whose turn cannot be read
        is left out as well, but that is noted in `gaps`: a game with such a hole is not a fair game."""
        self.minds, self.gaps, views = {}, [], {}
        self.diary = {}                                 # what each of them did this month, for whoever is testing them
        for key, saved in self.about.get("bots", {}).items():
            n = int(key)
            view, why = self.look(n, turn)
            if why:
                self.gaps.append({"nation": n, "month": turn, "why": why})
            if view is None:
                continue
            mind = Bot(saved["temper"], saved["seed"], saved["memory"])
            self.diary[n] = mind.turn(view)
            self.minds[n], views[n] = mind, view
        return views

    def look(self, nation: int, turn: int = 0) -> tuple[View | None, str]:
        """The view of a player who is to move in month *turn* (0: whichever the file is of). No view and no reason means the
        nation is gone: it has no lands, or the game took its turn file away. A reason means that its turn cannot be used."""
        if not self.turn_file(nation).exists():
            return None, ""
        try:
            view = self.view(nation)
            if not view.mine:
                return None, ""
            if turn and view.orders.turn != turn:
                return None, f"its turn file is still that of month {view.orders.turn}"
        except (OrderError, OSError) as exc:
            return None, f"{type(exc).__name__}: {exc}"
        return view, ""
