"""Whom can a province of ours recruit, and for how much?"""
from __future__ import annotations

from functools import lru_cache

from ...dominions import game_tables
from ...dominions.game_tables import DataError


def capital(view) -> int:
    """The home province, or 0 once it is lost."""
    if view.home:
        return view.home if view.home in view.mine else 0
    ours = set(game_tables.nation(view.orders.nation).sites)
    return next((n for n in sorted(view.mine) if ours & set(view.reports[n].sites)), 0)


def hiring(view, province: int) -> dict[str, dict[int, int]]:
    """Whom one of your provinces can recruit: {"commanders": {type: gold}, "troops": {type: gold}}.

    The nation's own lists, those of known magic sites, and what the local people offer. The game has the last word when it hosts.
    """
    now, own = view.reports[province], game_tables.nation(view.orders.nation)
    heads, bodies = list(own.open_commanders), list(own.open_troops)
    if now.fort and now.fort_holder == view.orders.nation:
        heads += (k for k in own.commanders if game_tables.kind(k).value(game_tables.LIMIT) >= 0)
        bodies += (k for k in own.troops if game_tables.kind(k).value(game_tables.LIMIT) >= 0)      # the game refuses Jotunheim its Niefel Giants
        if province == capital(view):
            heads += own.home_commanders
            bodies += own.home_troops
    for number in now.sites:
        here = site(number)
        if here:
            heads += here.commanders
            bodies += here.troops
    if province not in (capital(view), view.home):              # the game refuses them there
        troops, leaders = game_tables.locals_of(now.people or 0)
        heads += leaders
        bodies += troops
    if now.fort_holder not in (None, view.orders.nation):
        heads, bodies = [], []
    out: dict[str, dict[int, int]] = {"commanders": {}, "troops": {}}
    for part, kinds in (("commanders", heads), ("troops", bodies)):
        for k in dict.fromkeys(kinds):
            kind = game_tables.kind(k)
            if (cold := kind.value(game_tables.COLD_ONLY)) and view.chill(province) < cold - 10:
                continue        # frost giants and the like. Everybody else is hired in any climate and season
            if part == "commanders" and kind.mage and not now.lab or kind.sacred and not now.temple:
                continue
            out[part][k] = game_tables.gold(k, part == "commanders")
    return out


def silent_forts(view) -> list[int]:
    """Our forts where `hiring` finds no soldiers or no commanders at all. Hardly any nation is like that, so it is
    most likely our own mistake, and nothing else would tell: the bot just saves its gold."""
    ours = [n for n in sorted(view.mine) if view.reports[n].fort and view.reports[n].fort_holder == view.orders.nation]
    return [n for n in ours if not all(hiring(view, n).values())]


@lru_cache(None)
def site(number: int):
    try:
        return game_tables.site(number)
    except DataError:
        return None
