"""How a bot decides, one module for each decision. docs/PLAYERS.md lists the parts and how to try out another version of one."""
# each of these registers its versions
from . import (ahead, building, buying, dealing, errands, faith, follow, forecast, formations, garrisons, leading, magic, marches, marching, mercenaries,      # noqa: F401
               paced, prizes, recruiting, shopping, study, talk, waiting, war)
