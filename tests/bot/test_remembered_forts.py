"""A rival's fort stays known after our scout has left."""
from types import SimpleNamespace

from claudeminions.bot.decisions import remembered_forts

US, THEM, OTHERS = 60, 52, 53
CASTLE = 3


def month(fort, fort_holder=None, holder=THEM, memory=None, scouted=None):
    """What we see of land 6. *fort* is None while nobody of ours stands there."""
    m = SimpleNamespace(view=SimpleNamespace(reports={6: SimpleNamespace(fort=fort, fort_holder=fort_holder, scouted=scouted)}, holders={6: holder}, mine={6} if holder == US else set()), f=SimpleNamespace(nation=US), memory={} if memory is None else memory)
    remembered_forts.remember(m)
    return m.view.reports[6], m.memory


def test_a_fort_is_known_in_the_months_when_nobody_looks():
    _, memory = month(CASTLE)
    now, memory = month(None, memory=memory)
    assert (now.fort, now.fort_holder) == (CASTLE, THEM)
    now, _ = month(None, holder=None, memory=memory)            # nor do we need to see whose land it is
    assert now.fort == CASTLE


def test_it_is_forgotten_once_somebody_sees_it_gone_or_ours():
    for fort, fort_holder in ((0, None), (CASTLE, US)):
        _, memory = month(CASTLE)
        _, memory = month(fort, fort_holder, holder=US, memory=memory)
        assert month(None, memory=memory)[0].fort is None


def test_somebody_else_may_hold_it_later():
    _, memory = month(CASTLE)
    _, memory = month(CASTLE, OTHERS, holder=OTHERS, memory=memory)
    assert month(None, memory=memory)[0].fort_holder == OTHERS


def test_while_we_stand_before_it_the_land_counts_as_ours_and_the_fort_does_not():
    _, memory = month(CASTLE, THEM, holder=US)
    assert month(None, memory=memory)[0].fort_holder == THEM


def told(kind, besieging=False):
    return SimpleNamespace(fort=kind, besieging=besieging)


def test_scouts_next_door_name_a_fort():
    now, memory = month(None, scouted=told(CASTLE))
    assert (now.fort, now.fort_holder) == (CASTLE, THEM)
    assert month(None, memory=memory)[0].fort == CASTLE


def test_who_stands_before_a_fort_does_not_hold_it():
    _, memory = month(None, holder=OTHERS, scouted=told(CASTLE))
    assert month(None, holder=THEM, memory=memory, scouted=told(CASTLE, True))[0].fort_holder == OTHERS
    now, memory = month(None, holder=THEM, scouted=told(CASTLE, True))          # nobody knows whose it is
    assert (now.fort, now.fort_holder) == (CASTLE, None)
    assert month(None, holder=THEM, memory=memory, scouted=told(CASTLE))[0].fort_holder == THEM       # and then he took it
