/** Export the current BM25 rankings for every golden-dataset question.
 *
 *  Produces eval/runs/bm25-ts.json, scored by services/rag (rag.eval.retrieval). This keeps the
 *  Phase 0 baseline honest: it measures exactly the retriever the app uses today, not a port.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { BM25Index } from "../lib/bm25";
import type { Corpus } from "../lib/types";
import { EVAL_RUNS, GOLDEN_SET, KORPUS_JSON } from "./pfade";

const korpus = JSON.parse(readFileSync(KORPUS_JSON, "utf8")) as Corpus;
const index = new BM25Index(korpus.chunks);

const faelle = readFileSync(GOLDEN_SET, "utf8")
  .split("\n")
  .filter((zeile) => zeile.trim())
  .map((zeile) => JSON.parse(zeile) as { id: string; question: string });

const results: Record<string, { id: string; score: number }[]> = {};
for (const fall of faelle) {
  results[fall.id] = index
    .suchen(fall.question, 25)
    .map((t) => ({ id: t.chunk.id, score: Number(t.score.toFixed(4)) }));
}

mkdirSync(EVAL_RUNS, { recursive: true });
writeFileSync(
  join(EVAL_RUNS, "bm25-ts.json"),
  JSON.stringify(
    {
      system: "bm25-ts",
      description: "Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)",
      corpus_version: korpus.version,
      results,
    },
    null,
    2
  ) + "\n"
);
console.log(`eval/runs/bm25-ts.json: ${faelle.length} Fragen exportiert.`);
