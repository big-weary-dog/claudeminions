"""Who may use whom: see docs/bot/modules.md."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BOT = ROOT / "claudeminions" / "bot"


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
    ("questions", ("claudeminions.bot.decisions", "claudeminions.bot.bot_player", "claudeminions.bot.bot_settings", "claudeminions.bot_lab")),
    ("decisions", ("claudeminions.bot.bot_player", "claudeminions.bot_lab")),
    (".", ("claudeminions.bot_lab",)),
])
def test_a_layer_uses_only_those_below(folder, never):
    wrong = {f"{file.name} uses {used}" for file in (BOT / folder).glob("*.py") for used in uses(file)
             if any(used == n or used.startswith(n + ".") for n in never)}
    assert not wrong


@pytest.mark.parametrize("folder", [BOT / "questions", BOT / "decisions", ROOT / "claudeminions" / "bot_lab"], ids=lambda f: f.name)
def test_every_module_is_on_the_map(folder):
    told = (ROOT / "docs" / "bot" / "modules.md").read_text(encoding="utf8")
    assert not [f.name for f in folder.glob("*.py") if f.name != "__init__.py" and f"{folder.name}/{f.name}" not in told]
