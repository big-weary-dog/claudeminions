# Game recaps

Turns a game you played into one page: a map for every turn, events, orders and battle results.
`recaps/forgewar.json` is a finished example.

## Next time

1. **Before the first turn**, start this and leave it running. The game overwrites its save every turn, so without it
   only the last turn can be read afterwards. It only reads the game's folder.

       python scripts/recap.py keep "%APPDATA%/Dominions6/savedgames/mygame" --out out/recap/mygame/saves

2. **List who held what** on every turn, from those saves:

       python scripts/recap.py board out/recap/mygame/saves --map out/My_Map/My_Map.map --game mygame --nations Ulm Pythium

3. **Write the game file** in `recaps/`, using the example. Units are written `name start/kills/lost`.
4. **Build the page.** It refuses to build if ownership, province counts, battle sums or the saves disagree.

       python scripts/recap.py page recaps/mygame.json --map out/My_Map/My_Map.map --state out/recap/mygame/state.json \
           --saves out/recap/mygame/saves --save-name mygame --out out/war-report

If Claude played, `shots` pulls the screenshots out of the session transcript and `maps` rebuilds what the player
could see on each turn (scouting and snow) by matching them to the map picture.

## What comes from where

| | Save file | Screenshots |
|---|---|---|
| Who owns each province, population | yes | only where scouted |
| What the player could see, snow | no | yes |
| Battle reports, treasury, events, orders | not found yet | read by eye |

Only open saves of games that are yours alone. The host's file holds every player's secrets, so the reader opens
a game only when you give its exact name.
