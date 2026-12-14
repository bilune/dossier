"""Fuzzy matching of person and organization names as written in Spanish-speaking registries and
sanctions lists. Names compare token by token on a phonetic key, so accents, case, punctuation,
particles, token order and common Spanish spelling variants do not matter, and a missing middle
name costs little."""

import re
import unicodedata

HIT_THRESHOLD = 0.85
BLOCK = 3
INITIAL = 0.9
# Real names stay far below this; it bounds the pairing's cost on hostile input.
MAX_TOKENS = 12
SUFFIX = "~"
PARTICLES = frozenset({"DE", "DEL", "LA", "LAS", "LOS", "Y", "DA", "DI", "VON", "VAN", "EL"})
# Legal-form suffixes say nothing about which organization a name is.
LEGAL_FORMS = frozenset({"SA", "SRL", "SAS", "SAU", "SAIC", "SACI", "SC", "SE", "LTD", "LLC", "INC", "CORP"})
NON_LETTERS = re.compile(r"[^A-Z0-9 ]+")
# Spelling variants a Spanish speaker hears as the same sound, applied in order.
PHONETIC = (
    (re.compile(r"^H"), ""),
    (re.compile(r"([^C])H"), r"\1"),
    (re.compile(r"QU([EI])"), r"K\1"),
    (re.compile(r"C([EI])"), r"S\1"),
    (re.compile(r"G([EI])"), r"J\1"),
    (re.compile(r"CH"), "X"),
    (re.compile(r"C"), "K"),
    (re.compile(r"Q"), "K"),
    (re.compile(r"Z"), "S"),
    (re.compile(r"V"), "B"),
    (re.compile(r"W"), "U"),
    (re.compile(r"LL"), "Y"),
    (re.compile(r"I"), "Y"),
    (re.compile(r"(.)\1+"), r"\1"),
)


def tokens(name: str) -> list[str]:
    """Upper-case ASCII tokens without particles or legal forms. Dots join (S.R.L. is SRL); any other
    punctuation, symbol or space separates, before non-ASCII characters are dropped."""
    decomposed = unicodedata.normalize("NFKD", name).replace(".", "")
    spaced = "".join(" " if unicodedata.category(c)[0] in "PSZ" else c for c in decomposed)
    ascii_name = spaced.encode("ascii", "ignore").decode().upper()
    words = NON_LETTERS.sub(" ", ascii_name).split()
    return [w for w in words if w not in PARTICLES and w not in LEGAL_FORMS]


def phonetic(token: str) -> str:
    key = token
    for pattern, replacement in PHONETIC:
        key = pattern.sub(replacement, key)
    return key or token


def keys(name: str) -> list[str]:
    """Phonetic keys of a name's tokens."""
    return sorted({phonetic(t) for t in tokens(name)})


def block_keys(name: str) -> list[str]:
    """What a list indexes its entries under for candidate lookup: the first and the last letters of
    each phonetic key. A hit is found unless every one of its tokens differs from the name both near
    the start and near the end."""
    return sorted({k for key in keys(name) for k in (key[:BLOCK], SUFFIX + key[-BLOCK:])})


def matchable(name: str) -> bool:
    """Whether a name has anything to match on: at least one token longer than an initial."""
    return any(len(t) > 1 for t in tokens(name))


def score(query: str, candidate: str) -> float:
    """Similarity in [0, 1]. Each token of the shorter name pairs with a different token of the longer
    one so that the pairs' total is highest; the average is discounted lightly by how many tokens the
    longer name has left over. A name of initials alone says too little to match anything."""
    a, b = tokens(query)[:MAX_TOKENS], tokens(candidate)[:MAX_TOKENS]
    if not matchable(query) or not matchable(candidate):
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    ratios = [[_ratio(x, y) for y in longer] for x in shorter]
    total = _best_pairing(ratios, len(longer))
    coverage = len(shorter) / len(longer)
    similarity = total / len(shorter) * (0.85 + 0.15 * coverage)
    # One shared word (a surname alone) is too little to call two longer names the same.
    if len(shorter) == 1 < len(longer):
        similarity *= 0.8
    return round(similarity, 3)


def _best_pairing(ratios: list[list[float]], width: int) -> float:
    """The highest total over one-to-one pairings of rows to columns, exact and so independent of
    token order: a dynamic program over which rows are taken, one column at a time."""
    rows = len(ratios)
    best = {0: 0.0}
    for column in range(width):
        step = dict(best)
        for taken, total in best.items():
            for row in range(rows):
                if not taken & (1 << row):
                    key = taken | (1 << row)
                    step[key] = max(step.get(key, 0.0), total + ratios[row][column])
        best = step
    return best.get((1 << rows) - 1, 0.0)


def _ratio(a: str, b: str) -> float:
    if min(len(a), len(b)) == 1:
        # An initial stands for any name starting with it, as written.
        return INITIAL if a[0] == b[0] else 0.0
    x, y = phonetic(a), phonetic(b)
    return 1 - _distance(x, y) / max(len(x), len(y))


def _distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]
