"""How the chronicle words things. Several ways for each, so that it does not repeat itself."""
from __future__ import annotations

LINES: dict[str, tuple[str, ...]] = {
    "arrives": ("{who} comes to court. \"{motto}\"", "The doors open for {who}, who swears the oath and adds: \"{motto}\""),
    "joins": ("{officer} now follows {who}.", "{officer} kneels before {who}.", "{officer} has chosen a banner: that of {who}."),
    "rises": ("{who} is given {land}, and rises among the nobles.", "The keys of {land} are laid in the hands of {who}. The court has a new noble."),
    "falls": ("{who} has no fort left, and is a noble no more.", "Without walls there is no title. {who} is a captain again."),
    "moves": ("{who} now holds court in {land}.",),
    "takes": ("{officer}, sworn to {who}, takes {land}.", "{land} falls to {officer}. {who} will not let anyone forget it.",
              "{officer} plants the banner of {who} in {land}."),
    "crown takes": ("The crown's men take {land}.", "{land} is ours, by the crown's own hand."),
    "loses land": ("{land} is lost.", "No more riders come from {land}. It is lost."),
    "wins battle": ("The company of {who} wins the day at {land}.", "They will sing in the camp of {who} tonight: {land} is won."),
    "loses battle": ("The company of {who} is beaten at {land}.", "{who} lights candles for those who stayed at {land}."),
    "dies": ("{officer}, sworn to {who}, is dead.", "{who} has lost {officer}."),
    "gives land": ("{who} gives {land} to {to}.",),
    "gives officer": ("{officer} leaves the service of {who} for that of {to}.",),
    "gives gold": ("{who} sends {gold} gold to {to}.",),
    "claims": ("{who} claims {land}, held by {to}, before the court. \"{plea}\"", "In the open hall {who} lays claim to {land}, held by {to}. \"{plea}\""),
    "challenges": ("{who} throws down a glove before {to}, for {land}. \"{plea}\"", "{who} will have {land} from {to} by the sword. \"{plea}\""),
    "calls": ("{who} calls the court to arms, against {land}. \"{plea}\"", "\"To {land}!\" cries {who}. \"{plea}\""),
    "host marches": ("The crown's host answers the call, and marches on {land}.",),
    "yields": ("{to} yields {land} to {who}.",),
    "wins at court": ("The court gives {land} to {who}, {votes}.",),
    "loses at court": ("The court leaves {land} with {to}, {votes}. {who} bows, not very low.",),
    "wins by arms": ("{who} beats {to} in the field, and takes {land}.",),
    "loses by arms": ("{to} beats {who} in the field, and keeps {land}.",),
    "no winner": ("{who} and {to} fight over {land} until dark. Nobody has won, and nothing changes.",),
    "claim lapses": ("The claim of {who} to {land} is void. The land has changed hands.",),
}


def tell(kind: str, turn: int, **names: object) -> str:
    """One line of the chronicle. *turn* picks the wording."""
    ways = LINES[kind]
    text = ways[turn % len(ways)].format(**names)
    return text[:1].upper() + text[1:]
