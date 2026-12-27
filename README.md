# Pantokrator Forge

Makes maps for Dominions 6. You pick a kind of world, it forges several, keeps the one that scores best, and tells you which start looks weakest on paper and why.

Everything runs on your own PC. Nothing is uploaded.

## Start

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer.
2. Double-click `setup.bat` once. It downloads three libraries, about 70 MB.
3. Double-click `forge.bat`. Your browser opens on the forge. Leave the black window open while you use it.

## Use

- **Forge world** builds a map from the settings on the left.
- **Surprise me** rolls every setting whose padlock is open. Lock the ones you care about. The number of players and the map size start out locked.
- Drag to move, scroll to zoom, click a province to read it. With the map focused, the arrow keys, `+`, `-` and `0` work too.
- **Balance** is our estimate, from the map's features, of whether every start is about as good as the others. **Interest** asks whether there is anything worth fighting over. They are separate because the most even map can also be the dullest.
- **Install into Dominions 6** puts the map in the game's maps folder. In the game, choose Create World, then Loaded map, and enter the throne numbers the forge shows you, or the game adds thrones of its own.
- **Test it in the real game** has your copy of Dominions play two turns on the map without opening its window. It needs one god you have made and saved in the game.
- **Download as zip** gives you a file to send to a friend.
- **Watch a land-grab simulation** plays twelve peaceful turns on the map by the forge's own rules, with a turn slider, a chart and a closing story. It is not the real game.
- **Play out a real AI war** has your copy of Dominions play 30 turns on the map, computer against computer, then replays them. It takes about two minutes, and needs one Middle Age Ulm god you have made and saved in the game.
- **Copy share code** gives you one short line. Paste it into a friend's forge under **Share or load** and they get the same world, as long as they have the same version and plugins.
- **Save a poster** makes a picture with a title and key, kept under 10 MB for chat apps.
- **Realms** adds planes beyond the world, such as a hell to conquer or a void to cross, made anew for every map. In the game's Create World screen, set Underground Layout to None. See [docs/REALMS.md](docs/REALMS.md).
- **Nations** lets you name who is playing. Each capital then gets the home terrain its nation wants.

Worlds stay in the strip at the bottom until you close the black window. Tick two and press **Compare two** to see them side by side.

## Command line

```
forge.bat forge --players 8 --landform archipelago --theme drowned_coast --install
forge.bat forge --surprise --players 6
forge.bat batch --count 20 --players 6
forge.bat evaluate --config my-world.json
forge.bat plugins
```

## Play Dominions as a text adventure

`forge.bat adventure` opens a terminal and a map in your browser. A steward runs your nation, people come to you with
questions, and the real game plays out your answers. Some rivals are the game's own AI and some are scripted, each with its own temperament. The same page explains how a script or a
language model can play: [docs/PLAYERS.md](docs/PLAYERS.md).

Several people can share one nation, as captains and nobles with quarrels of their own: [docs/COURT.md](docs/COURT.md).

`forge.bat forge --help` lists every setting.

## Make it yours

Drop a Python file in `plugins/` to add a landform, a theme, a rule or a new way to judge maps. Three examples are there already: a kraken-shaped sea, a night of falling stars, and a hunt for good last stands. See [docs/PLUGINS.md](docs/PLUGINS.md). Plugins can do anything a program can, so only run ones you trust.

## What the scores mean

The balance score compares starts by rules of thumb used by map makers and by a simple simulation of the opening. It does not know how strong each nation is or how good its player is, and nobody has published win rates to check it against. We checked it against 188 real AI games. On default maps the starts came out nearly even on average, and the score did not predict which ones did better (see [docs/BALANCE_TEST.md](docs/BALANCE_TEST.md)). Treat a high score as "nothing looks wrong on paper", not as proof.
