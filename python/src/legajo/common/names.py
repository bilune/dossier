"""Fuzzy matching of person and organization names as written in Spanish-speaking registries and
sanctions lists. Names compare token by token on a phonetic key, so accents, case, punctuation,
particles, token order and common Spanish spelling variants do not matter, and a missing middle
name costs little."""

import re
import unicodedata

HIT_THRESHOLD = 0.85
BLOCK = 3
INITIAL = 0.9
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


def score(query: str, candidate: str) -> float:
    """Similarity in [0, 1]. Tokens pair up best pair first; each token of the shorter name gets one
    partner, and the average is discounted lightly by how many tokens the longer name has left over."""
    a, b = [phonetic(t) for t in tokens(query)], [phonetic(t) for t in tokens(candidate)]
    if not a or not b:
        return 0.0
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    pairs = sorted(
        ((_ratio(x, y), i, j) for i, x in enumerate(shorter) for j, y in enumerate(longer)), reverse=True
    )
    used_short: set[int] = set()
    used_long: set[int] = set()
    total = 0.0
    for ratio, i, j in pairs:
        if i not in used_short and j not in used_long:
            total += ratio
            used_short.add(i)
            used_long.add(j)
    coverage = len(shorter) / len(longer)
    similarity = total / len(shorter) * (0.85 + 0.15 * coverage)
    # One shared word (a surname alone) is too little to call two longer names the same.
    if len(shorter) == 1 < len(longer):
        similarity *= 0.8
    return round(similarity, 3)


def _ratio(a: str, b: str) -> float:
    if min(len(a), len(b)) == 1:
        # An initial stands for any name starting with it.
        return INITIAL if a[0] == b[0] else 0.0
    return 1 - _distance(a, b) / max(len(a), len(b))


def _distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]
