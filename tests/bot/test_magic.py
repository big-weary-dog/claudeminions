from types import SimpleNamespace

from claudeminions.bot.decisions import magic


def test_nobody_searches_from_afar_for_gems_that_lie_unused(monkeypatch):
    monkeypatch.setattr(magic.game_tables, "kind", lambda kind: None)
    monkeypatch.setattr(magic.mage_value, "research", lambda kind: 11)
    mage, augury = SimpleNamespace(unit=SimpleNamespace(kind=1)), SimpleNamespace(needs={"fire": 2}, gems=2)
    month = lambda fire: SimpleNamespace(memory={}, f=SimpleNamespace(gems={"fire": fire}))      # noqa: E731
    assert [magic.worth_it(month(fire), mage, augury, 7) for fire in (0, 30, 300)] == [True, True, False]
    assert magic.all_paths(month(300), mage, augury, 7)
