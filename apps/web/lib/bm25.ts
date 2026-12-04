import { tokenisieren } from "./german";
import type { Chunk, ScoredChunk } from "./types";

const K1 = 1.4;
const B = 0.72;

/** Aliases are the colloquial words a Mandant uses that never appear in the
 *  statute. Weighting them up is what makes "Kleinunternehmerregelung" reach
 *  § 19 UStG, whose text says only "Besteuerung der Kleinunternehmer". */
const ALIAS_GEWICHT = 3;
const TITEL_GEWICHT = 2;

interface IndexEintrag {
  chunk: Chunk;
  tf: Map<string, number>;
  laenge: number;
}

export class BM25Index {
  private eintraege: IndexEintrag[] = [];
  private df = new Map<string, number>();
  private avgLaenge = 0;

  constructor(chunks: Chunk[]) {
    for (const chunk of chunks) {
      const tokens = [
        ...tokenisieren(chunk.text),
        ...Array(TITEL_GEWICHT).fill(null).flatMap(() => tokenisieren(`${chunk.titel} ${chunk.fundstelle} ${chunk.werk}`)),
        ...Array(ALIAS_GEWICHT).fill(null).flatMap(() => tokenisieren(chunk.aliase.join(" "))),
      ];
      const tf = new Map<string, number>();
      for (const t of tokens) tf.set(t, (tf.get(t) ?? 0) + 1);
      for (const t of tf.keys()) this.df.set(t, (this.df.get(t) ?? 0) + 1);
      this.eintraege.push({ chunk, tf, laenge: tokens.length });
    }
    this.avgLaenge =
      this.eintraege.reduce((a, e) => a + e.laenge, 0) / Math.max(1, this.eintraege.length);
  }

  private idf(term: string): number {
    const n = this.eintraege.length;
    const df = this.df.get(term) ?? 0;
    return Math.log(1 + (n - df + 0.5) / (df + 0.5));
  }

  suchen(frage: string, top = 25): ScoredChunk[] {
    const anfrage = tokenisieren(frage);
    if (anfrage.length === 0) return [];

    const ergebnisse = this.eintraege.map((e) => {
      let score = 0;
      for (const term of anfrage) {
        const f = e.tf.get(term);
        if (!f) continue;
        const norm = f * (K1 + 1) / (f + K1 * (1 - B + B * (e.laenge / this.avgLaenge)));
        score += this.idf(term) * norm;
      }
      return { chunk: e.chunk, score };
    });

    return ergebnisse
      .filter((r) => r.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, top);
  }

  /** Max attainable score for this query, used to turn raw BM25 into a 0..1
   *  confidence we can threshold on. Without this the refusal gate would be
   *  tuned to a magic number that breaks the moment the corpus grows. */
  normalisieren(treffer: ScoredChunk[]): ScoredChunk[] {
    const max = treffer[0]?.score ?? 0;
    if (max <= 0) return treffer.map((t) => ({ ...t, score: 0 }));
    return treffer.map((t) => ({ ...t, score: t.score / max }));
  }
}
