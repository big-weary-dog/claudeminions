"""The court: its rules need no game, so nearly all of it is tested without one."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from claudeminions.court import table, wording
from claudeminions.court.facts import Facts, Land, Officer
from claudeminions.court.realm import Report
from claudeminions.court.rules import calls, claims, purse, ranks, rights, roles
from claudeminions.court.state import Court, Person
from claudeminions.court.table import Refused, Table

ROOT = Path("claudeminions/court")
MAY = {"state.py": set(), "facts.py": set(), "wording.py": set(), "__init__.py": set(),
       "rules/__init__.py": set(), "rules/roles.py": {"state", "facts"}, "rules/ranks.py": {"state", "facts"}, "rules/calls.py": {"state", "facts"}, "rules/purse.py": {"state", "facts"}, "rules/claims.py": {"state", "facts"},
       "rules/rights.py": {"state", "facts"}, "realm.py": {"dominions", "bot", "battles", "state", "facts"}, "table.py": {"wording", "realm", "rules", "state"},
       "server.py": {"text_adventure", "dominions", "bot", "battles", "map_maker", "realm", "table"}}


def test_every_part_uses_only_what_it_may():
    files = {f.relative_to(ROOT).as_posix(): f for f in ROOT.rglob("*.py")}
    assert set(files) == set(MAY), "a new part: say here and in docs/playing/court.md what it may use"
    for name, file in files.items():
        used = set()
        for node in ast.walk(ast.parse(file.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                used |= {node.module.split(".")[0]} if node.module else {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom | ast.Import):
                assert "claudeminions" not in ast.unparse(node)
        assert used <= MAY[name], f"{name} uses {used - MAY[name]}"
        assert len(file.read_text("utf-8").splitlines()) < 400, f"{name} has grown too long"


#   1 capital - 2 - 3 fort - 4 - 5 fort
def facts(month=3, gold=1000, forts=(1, 3, 5), lands=(1, 2, 3, 4, 5), officers=6, troops=10):
    return Facts(month, gold, 1, {n: Land(f"Land {n}", 100, n in forts, (n - 1, n + 1)) for n in lands},
                 {10 + i: Officer(f"Officer {i}", "Commander", 1 + i % 5, troops, 40) for i in range(officers)})


def court(*renown):
    return Court({f"p{i}": Person(f"p{i}", f"Name{i}", "Somewhere", "Yes.", f"key{i}", 1000 + i, r) for i, r in enumerate(renown, 1)})


def test_everyone_leads_someone_before_anyone_leads_two():
    c = court(50, 0, 0)
    roles.muster(c, facts(officers=3))
    assert [len(c.of(p)) for p in c.people] == [1, 1, 1]
    c = court(50, 0, 0)
    roles.muster(c, facts(officers=30))
    assert len(c.officers) <= 20 and len(c.of("p1")) > len(c.of("p2")) >= 1       # a third stays with the crown
    spy = facts(officers=2)
    spy.officers[11] = Officer("Shade", "Spy", 1, 0, 0)
    c = court(0, 0)
    roles.muster(c, spy)
    assert c.of("p1") == [10] and c.of("p2") == [11] and [p.id for p in roles.waiting(c, spy)] == ["p2"]
    roles.muster(c, facts(officers=3))
    c.officers[99] = "p1"
    roles.muster(c, facts(officers=30))
    assert 99 not in c.officers                                                 # who is dead leads nobody


def test_a_noble_needs_a_fort():
    c, f = court(4, 9, 0), facts()
    c.won[5] = "p1"
    roles.realm(c, f)
    assert c.people["p2"].seat == 3 and c.people["p1"].seat == 5                # to whoever took it, or else to the most renowned
    assert c.lands == {2: "p2", 3: "p2", 4: "p2", 5: "p1"} and not c.people["p3"].noble
    events = roles.realm(c, facts(lands=(1, 2, 3, 4)))
    assert ("falls", {"who": "p1"}) in events and not c.people["p1"].noble and not c.holds("p1")
    assert 1 not in c.lands                                                     # the capital is nobody's


def test_nobody_is_promised_gold_that_is_not_there():
    c, f = court(4, 9, 0), facts(gold=1000)
    roles.realm(c, f)
    purse.pay(c, f)
    assert [c.people[p].gold for p in c.people] == [purse.WAGE if not c.people[p].noble else round(100 * len(c.holds(p)) * purse.SHARE) for p in c.people]
    c.people["p3"].gold = 5000
    purse.pay(c, f)
    assert 0 <= purse.crown(c, f) < 5


def two_nobles():
    c, f = court(4, 9, 0), facts()
    c.won[5] = "p1"
    roles.realm(c, f)
    c.officers = {10: "p1", 11: "p2", 12: "p3"}
    return c, f


def test_claims_need_ground():
    c, f = two_nobles()
    for who, land, way, says in (("p1", 1, "court", "capital"), ("p1", 2, "court", "ground"), ("p1", 5, "court", "already"), ("p3", 4, "court", "fort"),
                                 ("p1", 9, "court", "our own"), ("p1", 4, "dance", "settled by")):
        with pytest.raises(ValueError, match=says):
            claims.make(c, f, who, land, way, "Mine!")
    claims.make(c, f, "p1", 4, "court", "It borders mine.")
    with pytest.raises(ValueError, match="One claim"):
        claims.make(c, f, "p1", 3, "court", "And that.")


def test_the_court_counts_voices_and_a_tie_changes_nothing():
    c, f = two_nobles()
    claim = claims.make(c, f, "p1", 4, "court", "It borders mine.")
    assert claims.count(c, claim) == {"by": 1, "against": 2}
    claims.speak(c, "p3", claim.id, "by", "Aye.")
    with pytest.raises(ValueError, match="side"):
        claims.speak(c, "p2", claim.id, "against", "No!")
    assert claims.settle(c, f, None)[0][0] == "loses at court" and c.lands[4] == "p2"
    c.people["p3"].renown = 5
    with pytest.raises(ValueError, match="rests for 6 more months"):
        claims.make(c, f, "p1", 4, "court", "Still.")
    f = facts(month=9)
    claim = claims.make(c, f, "p1", 4, "court", "Still.")
    claims.speak(c, "p3", claim.id, "by", "Aye.")
    assert claims.settle(c, f, None)[0][0] == "wins at court" and c.lands[4] == "p1" and not c.claims


def test_a_claim_by_arms_is_fought_unless_somebody_yields():
    c, f = two_nobles()
    fought = []
    claims.make(c, f, "p1", 4, "arms", "Come out!")
    events = claims.settle(c, f, lambda a, b: fought.append((a, b)) or "against")
    assert events[0][0] == "loses by arms" and fought == [([10], [11])] and c.lands[4] == "p2"
    assert (c.people["p1"].renown, c.people["p2"].renown) == (2, 11)
    f = facts(month=9)
    claim = claims.make(c, f, "p1", 4, "arms", "Again!")
    claims.answer(c, "p2", claim.id, "yield", "Take it.")
    assert claims.settle(c, f, None)[0][0] == "yields" and c.lands[4] == "p1"
    claims.make(c, f, "p1", 3, "arms", "And your seat.")                        # which costs a noble their title
    claims.settle(c, f, lambda a, b: "by")
    roles.realm(c, f)
    assert not c.people["p2"].noble


def test_orders_are_given_by_those_who_may():
    c, f = two_nobles()
    may = lambda p, **a: not rights.why_not(c, f, p, a)                                             # noqa: E731
    assert may("p1", do="move", who=10, to=4) and not may("p2", do="move", who=10, to=4) and not may("p1", do="move", who="Officer 0", to=4)
    assert may("p1", do="hire", at=5, troops={"1": 1}) and may("p1", do="hire", at=1, troops={"1": 1}) and not may("p1", do="hire", at=1, commanders={"1": 1}) and not may("p3", do="hire", at=5, troops={"1": 1})
    assert not may("p1", do="declare war", nation=7) and not may("p1", do="study", schools=[]) and not may("p1")
    assert not may("p3", do="hire", at=3, troops={"1": 1})                      # their commander stands there, but it is a noble's
    c.lands.pop(3)
    assert may("p3", do="hire", at=3, troops={"1": 1}) and not may("p3", do="hire", at=3, commanders={"1": 1})
    assert may("p1", do="forge", who=10, item=1) and not may("p3", do="forge", who=12, item=1)


def test_soldiers_go_to_who_paid_for_them_and_the_rest_are_shared():
    c = court(0, 0, 0)
    c.officers, c.levies = {10: "p1", 15: "p2", 11: "p3"}, [["p2", 1, 7, 3]]
    f = facts()                                                                 # 10 and 15 stand in land 1
    f.waiting[1] = {7: 5, 8: 4}
    piles = ranks.deal(c, f, 1)
    assert piles["p2"][7] >= 3 and sum(piles["p1"].values()) == 3 and sum(piles["p2"].values()) == 6 and "p3" not in piles
    assert piles["p1"] + piles["p2"] == {7: 5, 8: 4}
    share = ranks.gather(c, f, 15)
    c.orders["p2"] = [{"do": {"do": "gather", "who": 15, "troops": {str(k): n for k, n in share.items()}}}]
    assert sum(share.values()) == 6 and not ranks.gather(c, f, 15)
    c.lands[1] = "p1"                                                           # a noble's land: all are the noble's
    assert set(ranks.deal(c, f, 1)) == {"p1"}
    c.orders["p1"] = [{"do": {"do": "hire", "at": 1, "troops": {"7": 2}}}]
    ranks.levy(c)
    assert c.levies == [["p1", 1, 7, 2]]


def test_gifts():
    c, f = two_nobles()
    c.people["p2"].gold = 50
    roles.give(c, f, "p2", "p1", land=4)
    roles.give(c, f, "p2", "p3", gold=20)
    roles.give(c, f, "p2", "p3", officer=11)
    assert c.lands[4] == "p1" and c.people["p3"].gold == 20 and c.of("p3") == [11, 12]
    for gift in ({"land": 3}, {"gold": 31}, {"gold": -5}, {"officer": 10}, {"land": 5}):
        with pytest.raises(ValueError):
            roles.give(c, f, "p2", "p1", **gift)
    with pytest.raises(ValueError, match="captain"):
        roles.give(c, f, "p2", "p3", land=2)


def test_the_chronicle_has_words_for_everything():
    c, f = two_nobles()
    kinds = {n.value for part in ("table.py", "rules/roles.py", "rules/claims.py") for n in ast.walk(ast.parse((ROOT / part).read_text("utf-8")))
             if isinstance(n, ast.Constant) and n.value in wording.LINES}
    assert kinds == set(wording.LINES)
    names = dict.fromkeys(("who", "to", "land", "officer", "motto", "gold", "plea", "votes"), "x")
    assert all(wording.tell(k, i, **names) for k, ways in wording.LINES.items() for i in range(len(ways)))


class Pretend:
    """A realm without Dominions."""
    nation = "Nowhere"

    def __init__(self):
        self.now, self.next = facts(), Report()

    def facts(self):
        return self.now

    def options(self):
        return {"officers": {n: [{"do": "move", "to": [4]}] for n in self.now.officers}, "lands": {}, "about": {}}

    def place(self, n):
        return f"Land {n}"

    def draft(self, court, more=None):
        ok = not more or more[1].get("to") != 99
        return None, {"ok": ok, "said": "Done." if ok else "It is too far."} if more else None, {}, {}

    def odds(self, court, who, view):
        return {}

    def together(self, court, view, land, marching):
        return {"soldiers": dict.fromkeys(marching, 5)}

    def close(self, court, crown, wanted=0, calls=None):
        assert crown >= 0
        return self.next

    def duel(self, one, other):
        return "by"


@pytest.fixture
def seats(tmp_path):
    t = Table(Pretend(), tmp_path / "court.json")
    return t, [t.seat(t.join(n, "Somewhere", "Yes.")) for n in ("Ann", "Bo", "Cy")]


def test_a_month_at_the_table(seats, monkeypatch):
    t, (a, b, c) = seats
    monkeypatch.setattr(t, "_pass", t.month)                                    # at once, and not beside us
    mine = t.court.of(a)[0]
    t.do(a, "order", {"do": {"do": "move", "who": mine, "to": 4}})
    t.do(a, "order", {"do": {"do": "defend", "who": mine}})
    assert [o["do"]["do"] for o in t.court.orders[a]] == ["defend"]              # one thing a month
    with pytest.raises(Refused, match="far"):
        t.do(a, "order", {"do": {"do": "move", "who": mine, "to": 99}})
    assert len(t.court.orders[a]) == 1                                          # what was refused changes nothing
    with pytest.raises(Refused, match="follow you"):
        t.do(b, "order", {"do": {"do": "defend", "who": mine}})
    t.realm.next = Report(taken={5: mine}, battles=[(5, True, [mine])])
    t.realm.now = facts(month=4)
    with pytest.raises(Refused, match="half"):
        t.do(a, "call", {})
    for who in (a, b, c):
        t.do(who, "ready", {})
    me = t.court.people[a]
    assert t.facts.month == 4 and me.noble and me.renown == 6 and not me.ready and not t.court.orders
    again = Table(t.realm, t.file)
    assert again.court == t.court                                               # all of it is kept


def test_a_call_to_arms(seats):
    t, (a, b, _) = seats
    t.realm.now = t.facts = facts(lands=(1, 2, 3))
    for land, says in ((2, "own land"), (9, "border")):
        with pytest.raises(Refused, match=says):
            t.do(a, "summon", {"land": land})
    t.do(a, "summon", {"land": 4, "text": "To the hills!"})
    with pytest.raises(Refused, match="already"):
        t.do(b, "summon", {"land": 4})
    mine = t.court.of(b)[0]
    t.do(b, "order", {"do": {"do": "move", "who": mine, "to": 4}})
    call, = t.look(a)["calls"]
    assert call["going"] == {mine: b} and calls.marching(t.court, 4) == {mine: b}
    t.month()
    assert not t.court.calls


def test_the_crown_keeps_a_marshal_and_half_of_its_soldiers():
    f = Facts(3, 100, 1, {1: Land("Home", 1, True, ())}, {n: Officer(str(n), "Commander", 1, troops, 40) for n, troops in ((10, 30), (11, 20), (12, 5))}, {1: {7: 8}})
    c = court(0, 0)
    roles.muster(c, f)
    assert sorted(c.officers) == [11, 12]
    assert [sum(p.values()) for p in ranks.deal(c, f, 1).values()] == [2, 2]


def test_soldiers_are_shared_again_when_somebody_joins(tmp_path):
    realm = Pretend()
    realm.now = Facts(3, 100, 1, {1: Land("Home", 1, True, ())}, {n: Officer(str(n), "Commander", 1, 0, 40) for n in (10, 11)}, {1: {7: 8}})
    t = Table(realm, tmp_path / "court.json")
    taken = lambda: [o["do"]["troops"]["7"] for rows in t.court.orders.values() for o in rows]                  # noqa: E731
    t.join("Ann", "Somewhere", "")
    first = taken()
    t.join("Bo", "Somewhere", "")
    assert sum(first) == 8 and taken() == [4, 4]


def test_letters_and_keys_are_private(seats):
    t, (a, b, c) = seats
    t.do(a, "say", {"to": b, "text": "Let us take it from Cy."})
    t.do(a, "say", {"text": "Friends!"})
    t.do(a, "order", {"do": {"do": "defend", "who": t.court.of(a)[0]}})
    assert [len(t.look(p)["words"]) for p in (a, b, c)] == [2, 2, 1]
    import json
    for p in (b, c):
        seen = json.dumps(t.look(p))
        assert not any(q.key in seen for q in t.court.people.values()) and not t.look(p)["orders"]
    with pytest.raises(Refused):
        t.seat("")
    with pytest.raises(Refused):
        t.join("ann", "Elsewhere", "")


def test_a_month_that_fails_does_not_shut_the_court(seats, monkeypatch, capsys):
    t, (a, *_) = seats
    monkeypatch.setattr(t.realm, "close", lambda *_: 1 / 0)
    t.closing = True
    t._close()
    assert not t.closing and "could not pass" in t.court.deeds[-1].text
    t.do(a, "say", {"text": "What was that?"})


def test_nothing_that_is_shown_can_carry_code():
    for file in (ROOT / "static").glob("*.js"):
        assert "innerHTML" not in file.read_text("utf-8") and "insertAdjacent" not in file.read_text("utf-8")
    assert table.MOST_PEOPLE >= 8
