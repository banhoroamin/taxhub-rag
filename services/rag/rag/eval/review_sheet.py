"""Render the golden dataset as a human-readable review sheet (HTML).

Each case is shown next to the exact corpus passages it cites, with its key facts highlighted where
they appear verbatim. The sheet is a reading aid only: edits are made in `golden.jsonl`.

Spans are resolved from the Markdown sources in `corpus/`:
- statutes: a paragraph starts with "(n)" at the beginning of a line   -> "UStG-19#abs3"
- firm handbook: a section starts with "n.m Title" on its own line     -> "KANZLEI-FRIST-01#2.2"

Usage:
    python -m rag.eval.review_sheet [--dataset ...] [--corpus-dir ...] [--out ...]
"""

from __future__ import annotations

import argparse
import html
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from rag.domain import active_pack
from rag.eval.dataset import Case, load_cases

REPO_ROOT = Path(__file__).resolve().parents[4]

_STATUTE_PARAGRAPH = re.compile(r"^\s*\((\d+[a-z]?)\)\s", re.MULTILINE)
_HANDBOOK_SECTION = re.compile(r"^(\d+\.\d+)\s+\S.*$", re.MULTILINE)


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    citation: str
    tier: str
    spans: dict[str, str]


def _split_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    _, header, body = text.split("---", 2)
    meta: dict[str, str] = {}
    for line in header.strip().splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, body.strip()


def split_spans(body: str) -> dict[str, str]:
    """Cut a document body into addressable spans ("abs3", "2.2"). Text before the first marker
    is dropped; a document without markers yields no spans."""
    pattern, prefix = _STATUTE_PARAGRAPH, "abs"
    matches = list(pattern.finditer(body))
    if not matches:
        pattern, prefix = _HANDBOOK_SECTION, ""
        matches = list(pattern.finditer(body))
    spans: dict[str, str] = {}
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        spans[f"{prefix}{match.group(1)}"] = body[match.start() : end].strip()
    return spans


def load_documents(corpus_dir: Path) -> dict[str, Document]:
    documents: dict[str, Document] = {}
    for path in sorted(corpus_dir.glob("*.md")):
        if path.name.startswith("_"):
            continue
        meta, body = _split_front_matter(path.read_text(encoding="utf-8"))
        if "id" not in meta:
            continue
        documents[meta["id"]] = Document(
            id=meta["id"],
            title=meta.get("titel", ""),
            citation=meta.get("fundstelle", ""),
            tier=meta.get("tier", ""),
            spans=split_spans(body),
        )
    return documents


def _highlight(text: str, facts: tuple[str, ...]) -> str:
    escaped = html.escape(text)
    for fact in sorted(facts, key=len, reverse=True):
        needle = html.escape(fact)
        escaped = re.sub(
            re.escape(needle), lambda m: f"<mark>{m.group(0)}</mark>", escaped, flags=re.IGNORECASE
        )
    return escaped


def _fact_found(fact: str, texts: list[str]) -> bool:
    return any(fact.lower() in t.lower() for t in texts)


def _render_case(case: Case, documents: dict[str, Document]) -> str:
    cited: list[tuple[str, str | None]] = []
    for span in case.expected_spans:
        doc_id, _, span_id = span.partition("#")
        doc = documents.get(doc_id)
        cited.append((span, doc.spans.get(span_id) if doc else None))
    uncited_docs = [
        d for d in case.expected_docs if not any(s.startswith(d + "#") for s in case.expected_spans)
    ]
    passages = [text for _, text in cited if text]

    facts = "".join(
        f'<li class="{"ok" if _fact_found(f, passages) else "para"}">{html.escape(f)}</li>'
        for f in case.key_facts
    )
    blocks = []
    for span, text in cited:
        if text is None:
            blocks.append(
                f'<div class="span bad"><b>{html.escape(span)}</b> — span not found '
                "in the corpus file</div>"
            )
        else:
            blocks.append(
                f'<div class="span"><b>{html.escape(span)}</b>'
                f"<pre>{_highlight(text, case.key_facts)}</pre></div>"
            )
    for doc_id in uncited_docs:
        blocks.append(
            f'<div class="span warn"><b>{html.escape(doc_id)}</b> — expected document '
            "without a span</div>"
        )

    status = "reviewed" if case.reviewed else "to review"
    return f"""
<section class="case {"done" if case.reviewed else ""}" id="{case.id}">
  <header><span class="id">{case.id}</span>
    <span class="tag">{case.type}</span><span class="tag">{case.register}</span>
    <span class="tag behaviour">{case.expected_behavior}</span>
    <span class="status">{status}</span></header>
  <p class="question">{html.escape(case.question)}</p>
  {f'<ul class="facts">{facts}</ul>' if facts else ""}
  {f'<p class="notes">{html.escape(case.notes)}</p>' if case.notes else ""}
  {"".join(blocks)}
</section>"""


_CSS = """
body{font:15px/1.5 -apple-system,system-ui,sans-serif;max-width:980px;margin:2rem auto;
padding:0 1rem;color:#1c1c1c;background:#fafaf8}
h1{font-size:1.4rem}h2{margin-top:2.5rem;border-bottom:2px solid #ddd;padding-bottom:.3rem}
nav a{margin-right:.8rem}
.case{background:#fff;border:1px solid #e2e2e2;border-radius:8px;padding:1rem 1.2rem;margin:1rem 0}
.case.done{opacity:.55}
.id{font-weight:700;margin-right:.6rem}.tag{font-size:.75rem;background:#eef;border-radius:4px;
padding:.1rem .4rem;margin-right:.3rem}.behaviour{background:#efe}
.status{float:right;font-size:.8rem;color:#a40}.done .status{color:#080}
.question{font-size:1.05rem;font-weight:600;margin:.6rem 0}
.facts li.ok::marker{content:"✓  ";color:#080}.facts li.para::marker{content:"○  ";color:#888}
.notes{color:#555;font-style:italic;font-size:.9rem}
.span{border-left:3px solid #9ab;padding:.2rem .8rem;margin:.6rem 0;background:#f6f8fa}
.span pre{white-space:pre-wrap;font:13px/1.45 ui-monospace,monospace;margin:.3rem 0}
.span.bad{border-color:#c33;background:#fff0f0}.span.warn{border-color:#c90;background:#fff8e6}
mark{background:#ffe066;padding:0 1px}
"""


def render(cases: list[Case], documents: dict[str, Document]) -> str:
    groups: dict[str, list[Case]] = defaultdict(list)
    for case in cases:
        groups[case.expected_docs[0] if case.expected_docs else "REFUSE"].append(case)
    order = [d for d in documents if d in groups] + (["REFUSE"] if "REFUSE" in groups else [])

    todo = sum(not c.reviewed for c in cases)
    nav = " ".join(f'<a href="#g-{g}">{g} ({len(groups[g])})</a>' for g in order)
    sections = []
    for group in order:
        if group == "REFUSE":
            heading = "Refusal cases — check that the corpus does NOT answer them"
        else:
            doc = documents[group]
            heading = f"{doc.id} — {html.escape(doc.citation)}: {html.escape(doc.title)}"
        body = "".join(_render_case(c, documents) for c in groups[group])
        sections.append(f'<h2 id="g-{group}">{heading}</h2>{body}')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Golden set review</title><style>{_CSS}</style></head><body>
<h1>Golden set review — {len(cases)} cases, {todo} to review</h1>
<p>Grouped by first expected document. Edit <code>eval/datasets/golden.jsonl</code>, then
regenerate. ✓ and highlighted = key fact found verbatim in the cited spans; ○ = paraphrase, check it
by reading the passage.</p>
<nav>{nav}</nav>{"".join(sections)}</body></html>"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    pack = active_pack()
    parser.add_argument("--dataset", type=Path, default=pack.golden_set)
    parser.add_argument("--corpus-dir", type=Path, default=pack.corpus_dir)
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "eval/runs/golden-review.html")
    args = parser.parse_args()

    documents = load_documents(args.corpus_dir)
    cases = load_cases(args.dataset, known_doc_ids=set(documents))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(cases, documents), encoding="utf-8")

    unresolved = sorted(
        span
        for c in cases
        for span in c.expected_spans
        if span.partition("#")[2] not in documents[span.partition("#")[0]].spans
    )
    print(f"Review sheet written to {args.out}")
    if unresolved:
        print(f"Unresolved spans: {', '.join(sorted(set(unresolved)))}")


if __name__ == "__main__":
    main()
