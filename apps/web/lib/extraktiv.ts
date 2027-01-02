/** What the page shows when nobody writes an answer. Runs with NO model and NO service.
 *
 *  Design decision worth stating plainly: this mode never *asserts* an answer.
 *  It surfaces the passages from the knowledge base that best match the request
 *  and says so. That is deliberate. A reliable refusal gate needs semantic
 *  judgement, and measured on this corpus a raw BM25 threshold cannot separate a
 *  genuine in-corpus question (score 0.78) from an out-of-corpus one (score
 *  2.76). Rather than ship a refusal gate that is wrong in both directions, the
 *  fallback declines to make claims at all and presents sources for a human to
 *  read. Being a source finder is honest; being a bad oracle is not.
 *
 *  Its purpose is resilience: if the service is not running, the page degrades to
 *  something still useful instead of an error.
 */

import { chunks, index } from "./corpus";
import { tokenisieren } from "./german";
import type { Chunk, Quelle } from "./types";

const ANZAHL = 3;
const MINDESTSCORE = 1.0;

/** The sentences of a passage that share the most words with the question, so that a reader sees two
 *  or three lines rather than a wall of statute. In the order of the text and with "…" where
 *  something is left out: it must not read like one continuous quotation. */
export function auszug(text: string, frage: string, max = 3): string | undefined {
  const gesucht = new Set(tokenisieren(frage));
  const saetze = text
    .split(/\n+|(?<=\.)\s+(?=[A-ZÄÖÜ(])/)
    .map((satz) => satz.trim())
    .map((satz, stelle) => {
      const tokens = new Set(tokenisieren(satz));
      return { satz, stelle, treffer: [...gesucht].filter((t) => tokens.has(t)).length };
    });
  const beste = saetze
    .filter((s) => s.treffer > 0 && s.satz.length > 40)
    .sort((a, b) => b.treffer - a.treffer)
    .slice(0, max)
    .sort((a, b) => a.stelle - b.stelle);
  return (
    beste
      .map((s, i) => (i > 0 && s.stelle > beste[i - 1].stelle + 1 ? `… ${s.satz}` : s.satz))
      .join(" ") || undefined
  );
}

/** ADR 0006: internal sections only for a caller who is staff. */
export function sichtbar(chunk: Chunk, intern: boolean): boolean {
  return intern || chunk.sichtbarkeit === "public";
}

/** The best passages of the app's own corpus that the caller may see. Every match is ranked before
 *  the hidden ones are dropped, so they never take the place of a visible one. */
export function fundstellen(frage: string, intern: boolean): Quelle[] {
  return index()
    .suchen(frage, chunks().length)
    .filter((t) => t.score > MINDESTSCORE && sichtbar(t.chunk, intern))
    .slice(0, ANZAHL)
    .map(({ chunk }) => ({
      id: chunk.id,
      dokumentId: chunk.dokumentId,
      fundstelle: chunk.fundstelle,
      werk: chunk.werk,
      tier: chunk.tier,
      titel: chunk.titel,
      text: chunk.text,
      url: chunk.url,
      auszug: auszug(chunk.text, frage),
    }));
}
