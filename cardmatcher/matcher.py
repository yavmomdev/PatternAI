"""Core logic: which card is the blurred one, and which of the 4 options is it?"""
from dataclasses import dataclass, field

from . import features
from .library import squash

POSITIONS = ["top-left", "top-right", "bottom-left", "bottom-right"]


@dataclass
class Option:
    text: str                 # what OCR read
    name: str | None          # matched card name (None = not recognised)
    score: float | None       # similarity (None = unknown card)


@dataclass
class Result:
    options: list = field(default_factory=list)
    best: int | None = None   # index of the suggested option
    margin: float = 0.0       # best score minus runner-up
    hint: list = field(default_factory=list)   # [(name, score)] best look-alikes in the whole library
    note: str = ""            # shown when the answer is doubtful, e.g. "art looks like X"
    status: str = ""          # e.g. "Loading..."
    ms: str = ""              # timing info for the overlay


class Matcher:
    def __init__(self, cfg, library):
        self.cfg = cfg
        self.library = library
        self._sq = [squash(u) for u in library.unique]
        self._alias_cache = {}

    def swap_library(self, lib):
        """Atomically switch to a library that has extra (learned) cards."""
        self._sq = [squash(u) for u in lib.unique]
        self._alias_cache = {}
        self.library = lib

    def _aliases(self, text, cutoff):
        """Indices of library names that are spelled almost like `text` ('Armor' vs 'Armour')."""
        key = (text, cutoff)
        if key not in self._alias_cache:
            from rapidfuzz import fuzz, process

            hits = process.extract(squash(text), self._sq, scorer=fuzz.ratio, score_cutoff=cutoff, limit=4)
            self._alias_cache[key] = [h[2] for h in hits]
        return self._alias_cache[key]

    def query(self, card_img):
        """-> (query vector, per-name scores). ~2 ms."""
        q = features.query_vector(card_img)
        return q, self.library.scores(q)

    def hint(self, scores, k=3):
        return self.library.top(None, k, scores)

    def rank(self, scores, option_names, hint=None):
        """option_names: list of (text, name|None) for the 4 buttons."""
        opts = []
        for text, name in option_names:
            if name:
                idxs = {self.library.index_of(name)} | set(self._aliases(name, 88))   # spelling variants too
            elif text:
                idxs = set(self._aliases(text, 68))                                    # unreadable: best guess
            else:
                idxs = set()
            idxs.discard(None)
            score = max((float(scores[i]) for i in idxs), default=None)
            shown = name or (self.library.unique[max(idxs, key=lambda i: scores[i])] + "?" if idxs else None)
            opts.append(Option(text, shown, score))
        res = Result(options=opts, hint=hint or [])
        known = sorted(((o.score, i) for i, o in enumerate(opts) if o.score is not None), reverse=True)
        if known:
            res.best = known[0][1]
            res.margin = known[0][0] - (known[1][0] if len(known) > 1 else 0.0)
            unknown = sum(o.score is None for o in opts)
            top = res.hint[0] if res.hint else None
            if known[0][0] < 0.45 and top and top[1] >= 0.6:
                res.note = f"art looks like {top[0]} ({top[1]:.2f})"
                res.margin = min(res.margin, 0.0)          # force the "unsure" colour
            elif unknown and known[0][0] < 0.65:
                # the real card is probably the one button we have no picture for
                cand = [i for i, o in enumerate(opts) if o.score is None and (o.text or o.name)]
                if len(cand) == 1:
                    res.best, res.margin = cand[0], 0.0
                    res.note = "not in my library - best guess"
                else:
                    res.note = "a button was not recognised"
                    res.margin = min(res.margin, 0.0)
            elif unknown and known[0][0] < 0.75:
                res.note = "a button was not recognised"
                res.margin = min(res.margin, 0.0)
        return res
