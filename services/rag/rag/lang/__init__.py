"""Languages: what the core knows about the words of a language, whatever the domain (ADR 0007, 4).

A pack names its language (``language = "de"``) and adds its own vocabulary; a second German pack
would reuse :data:`GERMAN` unchanged.
"""

from types import MappingProxyType

from rag.lang.de import GERMAN
from rag.lang.language import Language, SuffixStep

LANGUAGES = MappingProxyType({"de": GERMAN})

__all__ = ["GERMAN", "LANGUAGES", "Language", "SuffixStep"]
