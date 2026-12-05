import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import korpusGebundelt from "@/data/corpus.json";
import { BM25Index } from "./bm25";
import type { Chunk, Corpus } from "./types";

/** In production the corpus is the JSON bundled at build time — which is exactly
 *  what `npm run ingest` produced during the build (see the `prebuild` script).
 *
 *  In development that would mean restarting the dev server after every
 *  `npm run ingest`, because both the bundled import and the memoised index go
 *  stale. That is a trap worth closing: retrieval silently keeps answering from
 *  the old corpus, which looks exactly like a broken ingest. So in dev we watch
 *  the file's mtime and rebuild the index when it changes. */
const IST_DEV = process.env.NODE_ENV === "development";
const PFAD = join(process.cwd(), "data", "corpus.json");

let aktuellerKorpus: Corpus = korpusGebundelt as unknown as Corpus;
let letzteAenderung = 0;
let indexCache: BM25Index | null = null;

function neuLadenFallsGeaendert(): void {
  if (!IST_DEV) return;
  try {
    const mtime = statSync(PFAD).mtimeMs;
    if (mtime === letzteAenderung) return;
    letzteAenderung = mtime;
    aktuellerKorpus = JSON.parse(readFileSync(PFAD, "utf8")) as Corpus;
    indexCache = null;
    console.log(
      `[TaxHub] Korpus neu geladen: ${aktuellerKorpus.chunks.length} Abschnitte aus ${aktuellerKorpus.dokumente} Quellen (Version ${aktuellerKorpus.version})`
    );
  } catch {
    // Keep serving the bundled corpus if the file is missing or mid-write.
  }
}

export function chunks(): Chunk[] {
  neuLadenFallsGeaendert();
  return aktuellerKorpus.chunks;
}

export function index(): BM25Index {
  neuLadenFallsGeaendert();
  if (!indexCache) indexCache = new BM25Index(aktuellerKorpus.chunks);
  return indexCache;
}

export function chunkById(id: string): Chunk | undefined {
  return chunks().find((c) => c.id === id);
}

export function statistik() {
  const alle = chunks();
  const nach = (t: Chunk["tier"]) => alle.filter((c) => c.tier === t).length;
  return {
    dokumente: aktuellerKorpus.dokumente,
    gesamt: alle.length,
    gesetz: nach("gesetz"),
    verwaltungsanweisung: nach("verwaltungsanweisung"),
    kanzlei: nach("kanzlei"),
    version: aktuellerKorpus.version,
  };
}

/** Retained for callers that used the previous constant exports. */
export const CHUNKS: Chunk[] = aktuellerKorpus.chunks;
export const KORPUS_VERSION = aktuellerKorpus.version;
