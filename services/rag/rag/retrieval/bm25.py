"""BM25: rank chunks by the words they share with the question.

For each word of the question, a chunk earns points:

    idf(word) * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / average length))

- ``idf`` (inverse document frequency) is the rarity of the word: one that few chunks contain says
  more about the topic than one that is everywhere.
- ``tf`` (term frequency) is how often the chunk contains the word. The fraction saturates: the
  tenth occurrence adds much less than the second. ``K1`` sets how fast.
- A long chunk contains more words by chance, so ``length`` counts against it. ``B`` sets how much
  (0: not at all, 1: in full proportion).

The score of a chunk is the sum over the words. This is a port of ``apps/web/lib/bm25.ts``, and
``tests/test_bm25_parity.py`` checks that both rank the golden questions alike. Two things are new
here: every search says what the caller may see, and every hit says where its score comes from.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from math import log

from rag.domain import VISIBILITIES
from rag.ingest.chunking import Chunk
from rag.retrieval.tokenizer import REFERENCE, Tokenizer

K1 = 1.4
B = 0.72

# A word in the title or the aliases is counted as if it occurred this many times. Aliases are the
# words people use that the source never does: they are how "Kleinunternehmerregelung" finds a
# statute that only says "Besteuerung der Kleinunternehmer".
TITLE_WEIGHT = 2
ALIAS_WEIGHT = 3


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    terms: Mapping[str, float]
    """Points per matched token, in the order of the question. They add up to ``score``."""
    itself: Set[str] = frozenset()
    """The paragraph references of the question that the passage's own citation has: it *is* that
    paragraph, and does not only mention it. Empty if the question names another law's paragraph
    of that number. They give no points of their own."""


@dataclass(frozen=True)
class _Entry:
    chunk: Chunk
    counts: Mapping[str, int]
    length: int
    names: Set[str]


class BM25Index:
    def __init__(
        self, chunks: Sequence[Chunk], tokenizer: Tokenizer, *, aliases: bool = True
    ) -> None:
        """``aliases=False`` builds the index as if no document had any: they give no points and
        are not part of the word statistics (rarity and length). It is there to measure what the
        hand-written aliases are worth. They count by default because the app's BM25 counts them,
        and both must rank alike.
        """
        self._tokenizer = tokenizer
        self._aliases = aliases
        self._entries = [self._entry(chunk) for chunk in chunks]
        # Iterating a Counter gives each token once: in how many chunks it occurs, not how often.
        self._chunks_with = Counter(token for entry in self._entries for token in entry.counts)
        total = sum(entry.length for entry in self._entries)
        self._average_length = total / max(1, len(self._entries))

    def _entry(self, chunk: Chunk) -> _Entry:
        tokenize = self._tokenizer.tokenize
        tokens = (
            tokenize(chunk.text)
            + TITLE_WEIGHT * tokenize(f"{chunk.title} {chunk.citation} {chunk.work}")
            + ALIAS_WEIGHT * tokenize(" ".join(chunk.aliases if self._aliases else ()))
        )
        names = frozenset(t for t in tokenize(chunk.citation) if t.startswith(REFERENCE))
        return _Entry(chunk, Counter(tokens), len(tokens), names)

    def _idf(self, token: str) -> float:
        containing = self._chunks_with[token]
        return log(1 + (len(self._entries) - containing + 0.5) / (containing + 0.5))

    def search(self, question: str, visible: Set[str], top: int = 25) -> list[Hit]:
        """The best chunks for a question, best first; equal scores keep the corpus order.

        ``visible`` is what the caller may see (``rag.domain.VISIBLE_TO``). It has no default, so it
        cannot be forgotten, and a hidden chunk is skipped before it is scored (ADR 0006): it takes
        no place in the ranking and never leaves the index. Word statistics do come from all
        chunks, so a passage scores the same for every audience. The price: hidden chunks have a
        small influence on how rare a word is, and so on the order of the visible ones.
        """
        if unknown := visible - set(VISIBILITIES):
            raise ValueError(f"unknown visibilities {sorted(unknown)}, expected {VISIBILITIES}")
        # A word asked twice counts twice.
        query = [(token, self._idf(token)) for token in self._tokenizer.tokenize(question)]
        asked = {token for token, _ in query if token.startswith(REFERENCE)}
        hits = [
            hit
            for entry in self._entries
            if entry.chunk.visibility in visible
            if (hit := self._score(entry, query, asked)).score > 0
        ]
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:top]

    def _score(self, entry: _Entry, query: list[tuple[str, float]], asked: Set[str]) -> Hit:
        score = 0.0
        terms: dict[str, float] = {}
        for token, idf in query:
            tf = entry.counts.get(token, 0)
            if not tf:
                continue
            length = entry.length / self._average_length
            points = idf * (tf * (K1 + 1) / (tf + K1 * (1 - B + B * length)))
            # Added one by one, as in TypeScript. sum() corrects rounding errors since Python 3.12,
            # so it could order two nearly equal scores differently.
            score += points
            terms[token] = terms.get(token, 0.0) + points
        return Hit(entry.chunk, score, terms, _itself(entry.names, asked))


def _itself(names: Set[str], asked: Set[str]) -> Set[str]:
    """What a citation (``names``) has of the references ``asked`` for. Nothing if the question
    gives the number a law and the citation has another one: § 4 EStG is not "§ 4 UStG"."""
    with_law = {
        token for token in asked if _has_law(token) and ":".join(token.split(":")[:2]) in names
    }
    return names & asked if not with_law or with_law & names else frozenset()


def _has_law(token: str) -> bool:
    """``para:19:ustg`` and ``para:19:ustg:3``, but not ``para:19`` or ``para:19:3``."""
    parts = token.split(":")
    return len(parts) > 2 and not parts[2][0].isdigit()
