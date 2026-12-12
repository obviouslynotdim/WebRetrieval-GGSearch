"""Tokenizer shared by the indexer and the query side.

Kept deliberately simple: lowercase, strip accents, split on anything
that isn't a letter or digit (version numbers like 7.39 stay whole), drop
stopwords. No stemming, because it mangles team and player names
("Falcons" -> "falcon", "Execration" -> "execr") and we care more about
those than about plurals.
"""
import re
import unicodedata

# version numbers like 7.39 stay one token; otherwise "7" and "39" match every patch.
# a trailing letter ("7.39e") is split off and dropped, so 7.39e still matches 7.39
TOKEN = re.compile(r"\d+(?:\.\d+)+|[a-z0-9]+")

# small list on purpose: words like "won", "vs", "final" carry meaning here
STOPWORDS = frozenset("""
a an and are as at be been being but by did do does for from had has have he her
his i if in into is it its me my no not of on or our she so such than that the
their them then there these they this those to too very was we were what when
where which while who whom why will with would you your
""".split())


def normalize(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def tokenize(text, aliases=None):
    """'Sibol’s KarlTzy at M5!' -> ['sibol', 'karltzy', 'm5']

    With aliases, known names become one canonical token first
    ('Rex Regum Qeon' -> 'rrq'). That happens before stopwords are dropped,
    so names like 'The International' still match.
    """
    tokens = TOKEN.findall(normalize(text))
    if aliases is not None:
        tokens = aliases.apply(tokens)
    return [t for t in tokens if t not in STOPWORDS and not (len(t) == 1 and t.isalpha())]
