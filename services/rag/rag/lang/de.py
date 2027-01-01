"""German, for lexical retrieval.

Mirrored by hand from ``apps/web/lib/german.ts``: ``tests/test_tokenizer_parity.py`` fails if the
two drift apart. Words of a domain (tax nouns, law abbreviations) belong to the pack, not here.
"""

from rag.lang.language import Language, SuffixStep

# Words that say nothing about the topic, including how people open a message ("Hallo", "bitte").
_STOPWORDS = (
    "aber", "alle", "allem", "allen", "aller", "alles", "als", "also", "am", "an", "ander",
    "andere", "anderem", "anderen", "anderer", "anderes", "auch", "auf", "aus", "bei", "bin",
    "bis", "bist", "da", "damit", "dann", "der", "den", "des", "dem", "die", "das", "dass",
    "dasselbe", "dazu", "dein", "deine", "denn", "derselbe", "dich", "dir", "du", "dies",
    "diese", "diesem", "diesen", "dieser", "dieses", "doch", "dort", "durch", "ein", "eine",
    "einem", "einen", "einer", "eines", "einig", "einige", "einigem", "einigen", "er", "ihn",
    "ihm", "es", "etwas", "euer", "eure", "fur", "für", "gegen", "gewesen", "hab", "habe",
    "haben", "hat", "hatte", "hatten", "hier", "hin", "hinter", "ich", "mich", "mir", "ihr",
    "ihre", "ihrem", "ihren", "ihrer", "ihres", "euch", "im", "in", "indem", "ins", "ist",
    "jede", "jedem", "jeden", "jeder", "jedes", "jene", "jenem", "jenen", "jener", "jenes",
    "jetzt", "kann", "kein", "keine", "keinem", "keinen", "keiner", "keines", "konnen",
    "können", "konnte", "könnte", "machen", "man", "manche", "manchem", "manchen", "mancher",
    "manches", "mein", "meine", "mit", "muss", "musste", "nach", "nicht", "nichts", "noch",
    "nun", "nur", "ob", "oder", "ohne", "sehr", "sein", "seine", "seinem", "seinen", "seiner",
    "seines", "selbst", "sich", "sie", "sind", "so", "solche", "solchem", "solchen", "solcher",
    "solches", "soll", "sollte", "sondern", "sonst", "uber", "über", "um", "und", "uns", "unse",
    "unsere", "unter", "viel", "vom", "von", "vor", "wahrend", "während", "war", "waren",
    "warst", "was", "weg", "weil", "weiter", "welche", "welchem", "welchen", "welcher",
    "welches", "wenn", "werde", "werden", "wie", "wieder", "will", "wir", "wird", "wirst", "wo",
    "wollen", "wollte", "wurde", "würde", "wurden", "zu", "zum", "zur", "zwar", "zwischen",
    "bzw", "ggf", "etc", "bitte", "frage", "hallo", "guten", "tag", "danke",
)  # fmt: skip

_NUMBER_WORDS = (
    ("zwei", 2), ("drei", 3), ("vier", 4), ("fünf", 5), ("sechs", 6), ("sieben", 7), ("acht", 8),
    ("neun", 9), ("zehn", 10), ("elf", 11), ("zwölf", 12), ("vierzehn", 14), ("fünfzehn", 15),
    ("zwanzig", 20), ("dreißig", 30), ("fünfzig", 50), ("hundert", 100),
    # "31. Dezember" and "31.12." are the same day.
    ("Januar", 1), ("Februar", 2), ("März", 3), ("April", 4), ("Mai", 5), ("Juni", 6), ("Juli", 7),
    ("August", 8), ("September", 9), ("Oktober", 10), ("November", 11), ("Dezember", 12),
)  # fmt: skip

GERMAN = Language(
    # "Umsatzsteuererklärung" and "Umsatzsteuererklaerung" must match.
    folding=(("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")),
    stopwords=_STOPWORDS,
    # Light stemming, not linguistically complete on purpose: aggressive stemming destroys terms of
    # art.
    suffixes=(
        SuffixStep(7, ("ungen", "heiten", "keiten", "schaften")),
        SuffixStep(6, ("ung", "heit", "keit", "nis", "erin", "innen")),
        SuffixStep(5, ("ern", "est", "end", "isch")),
        SuffixStep(4, ("en", "er", "es", "em", "et", "st", "te", "nd", "ie")),
        SuffixStep(3, ("e", "n", "s", "t", "r")),
    ),
    linking_morphemes=("es", "en", "s", "n"),
    number_words=_NUMBER_WORDS,
)
