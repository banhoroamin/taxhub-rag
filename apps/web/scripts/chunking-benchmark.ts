/** Chunking benchmark (ROADMAP Phase 1, task 3): the same BM25, the same questions, different cuts.
 *
 *  Run: npm run eval:chunking (or `make eval-chunking`, which also scores and writes the report).
 *  Reads the structural index (data/corpus.json) and writes one ranking per variant to eval/runs/:
 *
 *  - structural     one chunk per Absatz / handbook section / Rz. (what the app uses)
 *  - fixed-2000     windows of about 2,000 characters (~512 tokens), 15 % overlap: the default
 *                   of most tutorials, cut without looking at the structure
 *  - fixed-720      the same windows at the average size of a structural chunk, so a difference
 *                   to `structural` is the structure, not the size
 *  - neighbours     the structural chunks, each indexed together with the text of the sections
 *                   right before and after it in its document, returned and cited alone: the
 *                   model still reads one section. Tests whether a question's words are spread
 *                   over neighbouring paragraphs
 *  - windows-then-sections  rank documents with the fixed-720 windows, then return each document's
 *                   structural sections in their own BM25 order: find with windows, cite sections.
 *                   At most 3 sections per document first, then the rest, so one long document
 *                   (§ 18 UStG has 22 Absätze) cannot fill the list and hide the next sources
 *  - parent-child   search the structural chunks, return their parent: the whole § for a
 *                   statute and for a handbook document, the heading group ("9.1 ...") for a
 *                   BMF-Schreiben. Small chunks to find, big ones to read
 *  - document       one chunk per document (the Phase 0 index), for reference
 *
 *  Every variant is indexed by lib/bm25.ts with the same field weights (title 2×, aliases 3×).
 *  Variants whose passages are not index sections declare them (`passages` in the run): their
 *  length, their visibility (internal if any internal section overlaps them: fail closed) and the
 *  sections they contain. A window contains a section when at least half of the section's text
 *  lies inside it. The evaluator then counts a span hit when a passage contains the expected
 *  paragraph (services/rag/rag/eval/retrieval.py).
 *
 *  An experiment, not the app: nothing here changes what /api/ask retrieves.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { BM25Index } from "../lib/bm25";
import type { Chunk, Corpus } from "../lib/types";
import { EVAL_RUNS, GOLDEN_SET, KORPUS_JSON, KORPUS_QUELLEN } from "./pfade";

const korpus = JSON.parse(readFileSync(KORPUS_JSON, "utf8")) as Corpus;
const fragen = readFileSync(GOLDEN_SET, "utf8")
  .split("\n")
  .filter((zeile) => zeile.trim())
  .map((zeile) => JSON.parse(zeile) as { id: string; question: string });

const TOP = 25;
const UEBERLAPPUNG = 0.15;
const PRO_DOKUMENT = 3;

interface Passage {
  chars: number;
  visibility: "public" | "internal";
  covers: string[];
}

// --- the documents, rebuilt from their sections ------------------------------------------------

interface Dokument {
  id: string;
  abschnitte: Chunk[]; // in text order
  text: string; // the body, sections at their offsets
  fundstelle: string; // the document's own citation, from its front matter
}

function fundstelleAusQuelle(id: string): string {
  const kopf = readFileSync(join(KORPUS_QUELLEN, `${id}.md`), "utf8").split("\n---")[0];
  const zeile = kopf.split("\n").find((z) => z.startsWith("fundstelle:"));
  if (!zeile) throw new Error(`${id}: no fundstelle in the front matter`);
  return zeile.slice("fundstelle:".length).trim();
}

function dokumente(): Dokument[] {
  const nachId = new Map<string, Chunk[]>();
  for (const c of korpus.chunks) nachId.set(c.dokumentId, [...(nachId.get(c.dokumentId) ?? []), c]);
  return [...nachId].map(([id, abschnitte]) => {
    abschnitte.sort((a, b) => a.zeichen[0] - b.zeichen[0]);
    const laenge = abschnitte[abschnitte.length - 1].zeichen[1];
    const zeichen = Array<string>(laenge).fill(" ");
    for (const a of abschnitte) [...a.text].forEach((z, i) => (zeichen[a.zeichen[0] + i] = z));
    return { id, abschnitte, text: zeichen.join(""), fundstelle: fundstelleAusQuelle(id) };
  });
}

/** A passage made of document text: the document's fields, its own id and text. */
function passage(doc: Dokument, id: string, text: string, sichtbarkeit: Chunk["sichtbarkeit"]): Chunk {
  const erster = doc.abschnitte[0];
  return { ...erster, id, abschnitt: id.split("#")[1] ?? null, fundstelle: doc.fundstelle, ueberschrift: null, text, sichtbarkeit, saetze: [] };
}

function sichtbarkeitVon(abschnitte: Chunk[]): Chunk["sichtbarkeit"] {
  return abschnitte.some((a) => a.sichtbarkeit !== "public") ? "internal" : "public";
}

// --- variants ------------------------------------------------------------------------------------

interface Variante {
  name: string;
  /** A custom ranking (combined variants); default: search `chunks`. */
  ranking?: (frage: string) => { id: string; score: number }[];
  beschreibung: string;
  chunks: Chunk[];
  passagen?: Record<string, Passage>;
  /** Maps a retrieved chunk to the passage the model would read (parent-child). */
  elternteil?: (c: Chunk) => string;
}

function fenster(docs: Dokument[], groesse: number): Variante {
  const chunks: Chunk[] = [];
  const passagen: Record<string, Passage> = {};
  for (const doc of docs) {
    let start = 0;
    let n = 1;
    while (start < doc.text.length) {
      let ende = Math.min(start + groesse, doc.text.length);
      // End at a word boundary, so no word is cut in half.
      while (ende < doc.text.length && !/\s/.test(doc.text[ende])) ende++;
      const id = `${doc.id}#w${n++}`;
      const drin = doc.abschnitte.filter((a) => Math.min(ende, a.zeichen[1]) > Math.max(start, a.zeichen[0]));
      const enthalten = drin.filter((a) => {
        const innen = Math.min(ende, a.zeichen[1]) - Math.max(start, a.zeichen[0]);
        return innen * 2 >= a.zeichen[1] - a.zeichen[0];
      });
      const text = doc.text.slice(start, ende).trim();
      const sichtbarkeit = sichtbarkeitVon(drin);
      chunks.push(passage(doc, id, text, sichtbarkeit));
      passagen[id] = { chars: text.length, visibility: sichtbarkeit, covers: enthalten.map((a) => a.id) };
      if (ende >= doc.text.length) break;
      // The next window starts 15 % before this one ends, at the start of a word.
      start = Math.max(start + 1, ende - Math.round(groesse * UEBERLAPPUNG));
      while (start < doc.text.length && /\S/.test(doc.text[start - 1] ?? " ")) start++;
    }
  }
  return {
    name: `fixed-${groesse}`,
    beschreibung: `lib/bm25.ts over fixed windows of ~${groesse} characters, 15 % overlap, cut at word boundaries`,
    chunks,
    passagen,
  };
}

function elternUndKinder(docs: Dokument[]): Variante {
  // Statutes and handbook documents: the parent is the document. A BMF-Schreiben is too long for
  // that (the GoBD are 95,000 characters): the parent is the run of Rz. under one heading.
  const eltern = new Map<string, string>();
  const passagen: Record<string, Passage> = {};
  for (const doc of docs) {
    if (doc.abschnitte[0].tier !== "verwaltungsanweisung") {
      for (const a of doc.abschnitte) eltern.set(a.id, doc.id);
      continue;
    }
    let gruppe: Chunk[] = [];
    const schliessen = () => {
      if (gruppe.length === 0) return;
      const id = `${doc.id}#g-${gruppe[0].abschnitt}`;
      for (const a of gruppe) eltern.set(a.id, id);
      passagen[id] = {
        chars: gruppe.reduce((s, a) => s + a.text.length, 0),
        visibility: sichtbarkeitVon(gruppe),
        covers: gruppe.map((a) => a.id),
      };
      gruppe = [];
    };
    for (const a of doc.abschnitte) {
      if (a.ueberschrift) schliessen(); // a heading opens a new group
      gruppe.push(a);
    }
    schliessen();
  }
  return {
    name: "parent-child",
    beschreibung:
      "lib/bm25.ts over the structural chunks; each hit returns its parent (whole § / handbook document; heading group of Rz. for a BMF-Schreiben), scored by its best child",
    chunks: korpus.chunks,
    passagen,
    elternteil: (c) => eltern.get(c.id)!,
  };
}

function nachbarn(docs: Dokument[]): Variante {
  const chunks: Chunk[] = [];
  for (const doc of docs) {
    doc.abschnitte.forEach((a, i) => {
      const umfeld = [doc.abschnitte[i - 1], a, doc.abschnitte[i + 1]].filter(Boolean).map((x) => x.text);
      chunks.push({ ...a, text: umfeld.join("\n") }); // indexed text only; the id stays the section's
    });
  }
  return {
    name: "neighbours",
    beschreibung:
      "lib/bm25.ts over the structural chunks, each indexed with its neighbouring sections' text; returns the section alone",
    chunks,
    // What the model reads is the section itself, not the indexed text: declare the real length.
    passagen: Object.fromEntries(
      korpus.chunks.map((c) => [c.id, { chars: c.text.length, visibility: c.sichtbarkeit, covers: [c.id] }])
    ),
  };
}

function ganzeDokumente(docs: Dokument[]): Variante {
  return {
    name: "document",
    beschreibung: "lib/bm25.ts over whole documents (the Phase 0 index), for reference",
    chunks: docs.map((d) => passage(d, d.id, d.text.trim(), sichtbarkeitVon(d.abschnitte))),
  };
}

// --- run -----------------------------------------------------------------------------------------

function rangliste(v: Variante, index: BM25Index, frage: string): { id: string; score: number }[] {
  if (v.ranking) return v.ranking(frage);
  if (!v.elternteil) {
    return index.suchen(frage, TOP).map((t) => ({ id: t.chunk.id, score: Number(t.score.toFixed(4)) }));
  }
  // Parent-child: a parent ranks by its best child; each parent once.
  const gesehen = new Set<string>();
  const ergebnis: { id: string; score: number }[] = [];
  for (const t of index.suchen(frage, v.chunks.length)) {
    const id = v.elternteil(t.chunk);
    if (gesehen.has(id)) continue;
    gesehen.add(id);
    ergebnis.push({ id, score: Number(t.score.toFixed(4)) });
    if (ergebnis.length === TOP) break;
  }
  return ergebnis;
}

function fensterDannAbschnitte(fensterVariante: Variante): Variante {
  const fensterIndex = new BM25Index(fensterVariante.chunks);
  const abschnittIndex = new BM25Index(korpus.chunks);
  return {
    name: "windows-then-sections",
    beschreibung: `documents ranked by lib/bm25.ts over ${fensterVariante.name} windows; within each document, its structural sections in their BM25 order, at most ${PRO_DOKUMENT} per document before the rest`,
    chunks: korpus.chunks,
    ranking: (frage) => {
      const dokRang = new Map<string, number>();
      for (const t of fensterIndex.suchen(frage, fensterVariante.chunks.length)) {
        if (!dokRang.has(t.chunk.dokumentId)) dokRang.set(t.chunk.dokumentId, dokRang.size);
      }
      const abschnitte = abschnittIndex.suchen(frage, korpus.chunks.length).filter((t) => dokRang.has(t.chunk.dokumentId));
      // Stable sort: documents in window order, sections of one document in their own score order.
      abschnitte.sort((a, b) => dokRang.get(a.chunk.dokumentId)! - dokRang.get(b.chunk.dokumentId)!);
      // First pass: the best PRO_DOKUMENT sections of each document; then everything else.
      const proDok = new Map<string, number>();
      const erst = abschnitte.filter((t) => {
        const n = (proDok.get(t.chunk.dokumentId) ?? 0) + 1;
        proDok.set(t.chunk.dokumentId, n);
        return n <= PRO_DOKUMENT;
      });
      const rest = abschnitte.filter((t) => !erst.includes(t));
      return [...erst, ...rest].slice(0, TOP).map((t) => ({ id: t.chunk.id, score: Number(t.score.toFixed(4)) }));
    },
  };
}

const docs = dokumente();
const durchschnitt = Math.round(korpus.chunks.reduce((s, c) => s + c.text.length, 0) / korpus.chunks.length / 10) * 10;
const fixedDurchschnitt = fenster(docs, durchschnitt);
const varianten: Variante[] = [
  {
    name: "structural",
    beschreibung: "lib/bm25.ts over the structural chunks (Absatz / handbook section / Rz.), as in the app",
    chunks: korpus.chunks,
  },
  fenster(docs, 2000),
  fixedDurchschnitt,
  fensterDannAbschnitte(fixedDurchschnitt),
  nachbarn(docs),
  elternUndKinder(docs),
  ganzeDokumente(docs),
];

mkdirSync(EVAL_RUNS, { recursive: true });
for (const v of varianten) {
  const index = new BM25Index(v.chunks);
  const results = Object.fromEntries(fragen.map((f) => [f.id, rangliste(v, index, f.question)]));
  const datei = join(EVAL_RUNS, `chunk-${v.name}.json`);
  writeFileSync(
    datei,
    JSON.stringify(
      {
        system: `chunk-${v.name}`,
        description: v.beschreibung,
        corpus_version: korpus.version,
        ...(v.passagen ? { passages: v.passagen } : {}),
        results,
      },
      null,
      2
    ) + "\n"
  );
  console.log(`eval/runs/chunk-${v.name}.json: ${v.chunks.length} Chunks indexiert, ${fragen.length} Fragen.`);
}
