"""Who is asked first: a commander works for whoever had him first."""
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

from claudeminions.bot import bot_player
from claudeminions.bot.decisions.temperament import STEWARD


def test_the_war_plan_has_everybody_before_rituals_forging_and_searches(monkeypatch):
    """The three best battle mages of a real month all cast a small ritual, as rituals came first. Our god lost every second month to searches the same way."""
    whole = MagicMock()
    for name, module in list(vars(bot_player).items()):
        if isinstance(module, ModuleType) and module.__name__.startswith("claudeminions.bot.decisions."):
            monkeypatch.setattr(bot_player, name, getattr(whole, name))
    monkeypatch.setattr(bot_player, "Month", lambda *a: SimpleNamespace(f=SimpleNamespace(commanders=[]), notes=[], mark=lambda stage: None))
    bot_player.Bot(STEWARD).turn(None)
    order = [call[0] for call in whole.mock_calls]
    assert order.index("arming.arm") < order.index("choose_attacks.WAR") < order.index("battle_mages.follow") < order.index("magic.MAGIC") < order.index("idle_commanders.ERRANDS")
