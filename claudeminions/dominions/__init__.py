"""Everything that knows about Dominions 6 itself."""
from .run_game import GameCheck, check_in_game
from .install import InstallError, find_install, install_map, maps_dir
from .map_reader import Problem, lint
from .map_writer import ExportError, ExportResult, export

__all__ = ["export", "ExportResult", "ExportError", "lint", "Problem", "find_install", "maps_dir", "install_map",
           "InstallError", "check_in_game", "GameCheck"]
