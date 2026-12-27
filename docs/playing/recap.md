# Game recaps

Turns a game you played into one page: a map for every turn, with events, orders and battle results.
You write the game file. [`recap-example.json`](recap-example.json) shows its form. It needs no pretender, only your map and your saves.

## Steps

1. **Before the first turn**, start this and leave it running. The game overwrites its save every turn,
   so without it only the last turn can be read afterwards. Stop it with Ctrl+C.

       python scripts/make_recap.py keep "%APPDATA%/Dominions6/savedgames/mygame" --out out/recap/mygame/saves

2. **List who held what** on every turn:

       python scripts/make_recap.py board out/recap/mygame/saves --map out/My_Map/My_Map.map --game mygame --nations Ulm Pythium

3. **Write the game file.** In `changes`, a province number is a gain and a negative one a loss, per nation and turn.
   Units in battles are written `name start/kills/lost`.

4. **Build the page.** It refuses if ownership, province counts, battle sums or the saves disagree.

       python scripts/make_recap.py page mygame.json --map out/My_Map/My_Map.map --saves out/recap/mygame/saves --save-name mygame --out out/war-report

`board` and `page` take `--era early`, `middle` (default) or `late`.

Open only saves of games that are yours alone. The host's file holds every player's secrets, so it is read only when you give the game's exact name.

## If Claude played

Screenshots in the session transcript show what the player could see, including snow.

    python scripts/make_recap.py shots TRANSCRIPT --out out/recap/mygame
    python scripts/make_recap.py maps out/recap/mygame --map out/My_Map/My_Map.map --turns turns.json

`turns.json` names each turn's first and last screenshot: `{"1": [1, 8]}`. Then add `--state out/recap/mygame/state.json` to `page`.
Battle reports, treasury, events and orders are still read by eye.
