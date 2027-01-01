"""What lexical retrieval needs to know about a language."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SuffixStep:
    """One stemming step: at most one ending is cut from a long enough word."""

    longer_than: int
    """Only words with more characters than this are cut, so short words stay recognisable."""
    endings: tuple[str, ...]


@dataclass(frozen=True)
class Language:
    """Spelling, inflection and empty words, used by :mod:`rag.retrieval.tokenizer`."""

    folding: tuple[tuple[str, str], ...] = ()
    """Letter → replacement, applied in order to lower-cased text: "ä" → "ae"."""
    stopwords: tuple[str, ...] = ()
    """Words without meaning for a search, as written; the tokenizer folds them."""
    suffixes: tuple[SuffixStep, ...] = ()
    """Stemming steps, applied one after the other."""
    linking_morphemes: tuple[str, ...] = ()
    """Letters between two parts of a compound, tried in order: the "s" of "Arbeitsvertrag"."""
    number_words: tuple[tuple[str, int], ...] = ()
    """Numbers written as words: "zehn Jahre" says the same as "10 Jahre". Only the evaluation of
    answers reads them. "Ein" is missing, it is mostly an article."""
