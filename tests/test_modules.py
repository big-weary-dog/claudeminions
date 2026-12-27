"""Who may use whom: see docs/MODULES.md."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLAYERS = ROOT / "pforge" / "players"


def uses(file: Path) -> set[str]:
    """Every module of ours that this file imports, by its full name."""
    package, out = file.relative_to(ROOT).with_suffix("").parts[:-1], set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf8"))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = ".".join([*package[:len(package) - node.level + 1], *filter(None, [node.module])]) if node.level else node.module
            out |= {base} | {f"{base}.{a.name}" for a in node.names}
    return out


@pytest.mark.parametrize("folder, never", [
    ("ask", ("pforge.players.brain", "pforge.players.bots", "pforge.players.dials", "pforge.lab")),
    ("brain", ("pforge.players.bots", "pforge.lab")),
    (".", ("pforge.lab",)),
])
def test_a_layer_uses_only_those_below(folder, never):
    wrong = {f"{file.name} uses {used}" for file in (PLAYERS / folder).glob("*.py") for used in uses(file)
             if any(used == n or used.startswith(n + ".") for n in never)}
    assert not wrong


@pytest.mark.parametrize("folder", [PLAYERS / "ask", PLAYERS / "brain", ROOT / "pforge" / "lab"], ids=lambda f: f.name)
def test_every_module_is_on_the_map(folder):
    told = (ROOT / "docs" / "MODULES.md").read_text(encoding="utf8")
    assert not [f.name for f in folder.glob("*.py") if f.name != "__init__.py" and f"{folder.name}/{f.name}" not in told]
