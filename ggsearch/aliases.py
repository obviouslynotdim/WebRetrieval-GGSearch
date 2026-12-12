"""Team / tournament nicknames (see aliases.tsv)."""
import re
from pathlib import Path

ALIASES_PATH = Path(__file__).with_name("aliases.tsv")

TOKEN = re.compile(r"[a-z0-9]+")
NUMBERED_TI = re.compile(r"ti\d{1,2}$")      # ti9, ti12 -> also "ti"
MLBB_WORLDS = re.compile(r"m[1-9]$")          # m5 world championship


class Aliases:
    def __init__(self, entries):
        """entries: list of (canonical, game, [names])"""
        self.phrases = {}   # tuple of tokens -> canonical
        self.games = {}     # canonical -> game
        for canonical, game, names in entries:
            self.games[canonical] = game
            for name in [canonical, *names]:
                toks = tuple(TOKEN.findall(name.lower()))
                if toks:
                    self.phrases[toks] = canonical
        self.longest = max((len(p) for p in self.phrases), default=1)

    @classmethod
    def load(cls, path=ALIASES_PATH):
        entries = []
        for line in Path(path).read_text(encoding="utf8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            canonical, game, names = line.split("\t")
            entries.append((canonical.strip(), game.strip(), [n.strip() for n in names.split("|") if n.strip()]))
        return cls(entries)

    def apply(self, tokens):
        """Replace known names with their canonical token, longest match first."""
        out = []
        i = 0
        while i < len(tokens):
            for n in range(min(self.longest, len(tokens) - i), 0, -1):
                canonical = self.phrases.get(tuple(tokens[i:i + n]))
                if canonical:
                    out.append(canonical)
                    i += n
                    break
            else:
                out.append(tokens[i])
                if NUMBERED_TI.match(tokens[i]):
                    out.append("ti")
                i += 1
        return out

    def game_hint(self, tokens):
        """The one game the query is clearly about, or None."""
        games = set()
        for t in tokens:
            if t in ("dota", "dota2") or NUMBERED_TI.match(t):
                games.add("dota2")
            elif t == "valorant":
                games.add("valorant")
            elif MLBB_WORLDS.match(t):
                games.add("mlbb")
            elif self.games.get(t, "any") != "any":
                games.add(self.games[t])
        return games.pop() if len(games) == 1 else None
