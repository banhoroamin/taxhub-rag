/** Sentence numbers ("Satz") of a section, read from the superscripts the corpus writes before
 *  each sentence ("(3) ¹Ein Unternehmer … ²Der Verzicht …").
 *
 *  Mirrors services/rag/rag/ingest/sentences.py (`spans`): the parity test compares the result
 *  for every chunk. Numbers inside a list item ("1. …", "a) …") or on a line indented under one
 *  are the item's own ("Nummer 5 Satz 2") and are not counted. */

const NUMMER = /[⁰¹²³⁴⁵⁶⁷⁸⁹]+/g;
const PUNKT = /^(?:\d+[a-z]?\.|[a-z]{1,2}\)|[-–•])[ \t]/;
const ZIFFERN: Record<string, string> = {
  "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
};

/** Tiers whose sections are numbered by sentence (pack.toml, [chunking.sentences]). */
export const SATZ_TIERS = new Set(["gesetz"]);

function verschachtelt(zeile: string): boolean {
  return zeile.startsWith(" ") || zeile.startsWith("\t") || PUNKT.test(zeile);
}

/** [start, end) of Satz 1, 2, 3 … in `text`; empty for a section with one sentence.
 *  Throws if the numbers do not run 1, 2, 3 … */
export function saetze(text: string): [number, number][] {
  const marken: { start: number; n: number }[] = [];
  let versatz = 0;
  for (const zeile of text.split("\n")) {
    if (!verschachtelt(zeile)) {
      for (const m of zeile.matchAll(NUMMER)) {
        const n = Number([...m[0]].map((z) => ZIFFERN[z]).join(""));
        marken.push({ start: versatz + m.index!, n });
      }
    }
    versatz += zeile.length + 1;
  }
  const out: [number, number][] = marken.map((m, i) => {
    if (m.n !== i + 1) {
      throw new Error(`Satz ${m.n} statt Satz ${i + 1}: ${JSON.stringify(text.slice(m.start, m.start + 40))}`);
    }
    const ende = i + 1 < marken.length ? marken[i + 1].start : text.length;
    return [m.start, text.slice(0, ende).trimEnd().length];
  });
  if (out.length === 1) throw new Error(`nur ein nummerierter Satz: ${JSON.stringify(text.slice(0, 40))}`);
  return out;
}
