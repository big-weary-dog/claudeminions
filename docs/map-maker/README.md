# The map maker

It makes maps for Dominions 6. You choose a kind of world. It generates several, keeps the best scoring one and says which
start looks weakest on paper, and why. Everything runs on your own PC.

## Start

1. Install [Python](https://www.python.org/downloads/) 3.11 or newer.
2. Run `setup.bat` once. It downloads the libraries.
3. Run `map-maker.bat`. It opens in your browser. Leave the black window open while you use it.

`python -m claudeminions` does the same.

## Use

- **Forge world** builds a map from the settings on the left. **Surprise me** rolls every setting that is not locked.
- **Install into Dominions 6** copies the map into the game. In Create World choose Loaded map, and set the throne numbers
  shown, or the game adds thrones of its own.
- **Test it in the real game** has your copy of Dominions play two turns on the map without a window. It needs one god
  that you have made and saved in the game.

From the command line:

```
map-maker.bat make-map --players 8 --landform archipelago --theme drowned_coast --install
map-maker.bat batch --count 20 --players 6
map-maker.bat make-map --help
```

The other commands are `evaluate`, `check-game`, `lint` and `plugins`.

## How a map comes to be

| Step | What happens | Code |
|---|---|---|
| World | Your settings and a seed. The same pair gives the same world | `claudeminions/map_maker/world` |
| Generate | Stages place capitals, terrain, borders, thrones and names | `claudeminions/map_maker/generate` |
| Judge | Balance and interest are scored apart. The best candidate wins | `claudeminions/map_maker/judge` |
| Paint | The world becomes a picture | `claudeminions/map_maker/paint` |
| Export | The game's own map files are written | `claudeminions/dominions/map_writer.py` |

A good score means nothing looks wrong on paper. It is not proof that a map is fair.

## More

- [Realms](realms.md): extra planes such as a hell or a void.
- [Plugins](plugins.md): add your own landforms, themes, stages and measures.
- [Fairness](fairness.md): what the scores mean and what a test against real games found.
- [Game files](../dominions/game-files.md): the map format and what the game confirmed.
