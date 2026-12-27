"""AI-against-AI games in the real Dominions 6, to see how our maps actually play."""
from .play import available, home_kinds, pick_nations, ready, play_war
from .game_log import Event, GameLog, Turn
from .tournament import Result, analyse, compare, latin_square, tournament

__all__ = ["play_war", "tournament", "analyse", "compare", "latin_square", "Result", "GameLog", "Turn", "Event",
           "available", "home_kinds", "pick_nations", "ready"]
