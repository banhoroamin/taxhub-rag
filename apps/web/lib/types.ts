/** Corpus tiers. The UI renders these differently so a user always knows
 *  whether an answer rests on statute, on tax-authority guidance, or on the
 *  firm's own internal knowledge. */
export type Tier = "gesetz" | "verwaltungsanweisung" | "kanzlei";

export interface Chunk {
  /** Stable, human-readable citation id, e.g. "UStG-19" or "KANZLEI-FRIST-01". */
  id: string;
  tier: Tier;
  /** Short work title, e.g. "Umsatzsteuergesetz (UStG)". */
  werk: string;
  /** Paragraph / section reference, e.g. "§ 19 UStG". */
  fundstelle: string;
  /** Human title of the provision, e.g. "Besteuerung der Kleinunternehmer". */
  titel: string;
  /** Verbatim source text. Never paraphrased. */
  text: string;
  /** Canonical public URL the citation links to. */
  quelle: string;
  /** Retrieval-time date of the source snapshot (ISO). */
  stand: string;
  /** Colloquial terms a Mandant would actually use. Indexed alongside the text
   *  so "Kleinunternehmerregelung" finds § 19 UStG even though the statute
   *  never uses that word. */
  aliase: string[];
}

export interface Corpus {
  version: string;
  chunks: Chunk[];
}

export interface ScoredChunk {
  chunk: Chunk;
  score: number;
}

export type Kategorie =
  | "Umsatzsteuer"
  | "Fristen & Verfahren"
  | "Gewinnermittlung & Abschreibung"
  | "Aufbewahrung & GoBD"
  | "Kanzleiorganisation"
  | "Sonstiges";

export interface IntakeRecord {
  rohtext: string;
  kategorie: Kategorie;
  dringlichkeit: "hoch" | "mittel" | "niedrig";
  begruendungDringlichkeit: string;
  entitaeten: { feld: string; wert: string }[];
  rueckfragen: string[];
}

export interface Zitat {
  id: string;
  fundstelle: string;
  werk: string;
  tier: Tier;
  titel: string;
  text: string;
  quelle: string;
}

export interface DraftResponse {
  betreff: string;
  email: string;
  checkliste: { posten: string; warum: string }[];
  rueckfragen: string[];
  verwendeteQuellen: string[];
  verworfeneZitate: string[];
}

export interface AskResponse {
  /** "generativ" = full model-backed answer. "extraktiv" = no-model fallback
   *  that surfaces matching passages without asserting an answer. Always shown
   *  in the UI so nobody mistakes degraded output for the primary behaviour. */
  modus: "generativ" | "extraktiv";
  status: "beantwortet" | "eskalation";
  intake: IntakeRecord;
  antwort?: string;
  zitate: Zitat[];
  /** Citation ids the model emitted that did NOT exist in the retrieved set.
   *  Surfaced in the UI on purpose: this is the anti-hallucination guarantee. */
  verworfeneZitate: string[];
  eskalationsgrund?: string;
  /** Operator-facing banner, e.g. why the generative mode is unavailable. */
  hinweis?: string;
  diagnostik: {
    kandidaten: number;
    besterScore: number;
    schwelle: number;
    ausgewaehlt: string[];
  };
}
