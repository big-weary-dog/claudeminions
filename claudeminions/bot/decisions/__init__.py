"""How a bot decides, one module for each decision. docs/bot/trying-changes.md lists the parts and how to try out another version of one."""
# each of these registers its versions
from . import (
    look_ahead, building, choose_soldiers, share_out_soldiers, extra_captain, idle_commanders, prophets_and_thrones,
    follow_up_attack, win_chances, formations, remembered_garrisons, assign_leaders, magic, army_moves, march_range,
    mercenaries, march_groups, land_worth, recruiting, buy_for_all_lands, research, diplomacy, wait_or_attack,
    choose_attacks,
)
