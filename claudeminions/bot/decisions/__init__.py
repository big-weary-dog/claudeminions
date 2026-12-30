"""How a bot decides, one module for each decision. docs/bot/trying-changes.md lists the parts and how to try out another version of one."""
# each of these registers its versions
from . import (
    look_ahead, building, choose_soldiers, idle_commanders, prophets_and_thrones,
    win_chances, formations, remembered_garrisons, assign_leaders, magic, army_moves, march_range,
    mercenaries, land_worth, recruiting, spying, research, diplomacy,
    choose_attacks, campaign, follow_up_attack, sieges, feeding, many_mages,
)
