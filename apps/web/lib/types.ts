/** A citation marker in model output: "[UStG-19#abs3]", "[KANZLEI-FRIST-01#2.2]". Chunk ids
 *  contain "#" and "."; a pattern without them would silently drop every section citation and
 *  report it as invented. */
export const ZITAT_ID = /\[([A-Za-z0-9ÄÖÜäöü_.#\-]+)\]/g;

/** Corpus tiers. The UI renders these differently so a user always knows
 *  whether an answer rests on statute, on tax-authority guidance, or on the
 *  firm's own internal knowledge. */
export type Tier = "gesetz" | "verwaltungsanweisung" | "kanzlei";

/** ADR 0006: who may see a passage. Values are the core's (services/rag/rag/domain.py). */
export type Sichtbarkeit = "public" | "internal";

/** One section of a source document: an Absatz of a statute, a numbered section of the firm
 *  handbook. This is what the index ranks and what the model cites. */
export interface Chunk {
  /** Stable, human-readable citation id, e.g. "UStG-19#abs3" or "KANZLEI-FRIST-01#2.2";
   *  the document id alone when a document is not split. */
  id: string;
  /** The source document, e.g. "UStG-19". */
  dokumentId: string;
  /** The fragment after "#" ("abs3", "2.2"), null for a whole document. */
  abschnitt: string | null;
  tier: Tier;
  /** Short work title, e.g. "Umsatzsteuergesetz (UStG)". */
  werk: string;
  /** Citation of this section, e.g. "§ 19 Abs. 3 UStG". */
  fundstelle: string;
  /** Title of the document, e.g. "Besteuerung der Kleinunternehmer". */
  titel: string;
  /** The section's own heading, if it has one ("Beratene Fälle"). */
  ueberschrift: string | null;
  /** Verbatim slice of the source text. Never paraphrased. */
  text: string;
  /** Where the text sits in the document body: [start, end). */
  zeichen: [number, number];
  sichtbarkeit: Sichtbarkeit;
  /** First 16 hex chars of sha256(text): changes whenever the text changes. */
  hash: string;
  /** [start, end) of Satz 1, 2, 3 … in `text`, from the numbers before each sentence ("¹Ein …
   *  ²Der …"); empty when the section has one sentence or its tier is not counted by sentence. */
  saetze: [number, number][];
  /** The source document's URL, or "intern". */
  quelle: string;
  /** Where the citation links to: this section in its source ("…#Abs3", a text fragment,
   *  "…pdf#page=12"); null for a source that is not a web address (lib/abschnittslink.ts). */
  url: string | null;
  /** Retrieval-time date of the source snapshot (ISO). */
  stand: string;
  /** Colloquial terms a Mandant would actually use. Indexed alongside the text
   *  so "Kleinunternehmerregelung" finds § 19 UStG even though the statute
   *  never uses that word. */
  aliase: string[];
}

export interface Corpus {
  version: string;
  /** Number of source documents the chunks come from. */
  dokumente: number;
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
  /** Link to the section in its source, null for an internal document. */
  url: string | null;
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
