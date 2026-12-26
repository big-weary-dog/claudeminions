"""How a bot decides, one module for each decision. docs/PLAYERS.md lists the parts and how to try out another version of one."""
# each of these registers its versions
from . import (ahead, building, buying, captains, errands, faith, forecast, formations, garrisons, leading, magic, marches, prizes, recruiting,      # noqa: F401
               shopping, study, talk, war)
