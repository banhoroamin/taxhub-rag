/** Export the current BM25 rankings for every golden-dataset question.
 *
 *  Produces eval/runs/bm25-ts.json, scored by services/rag (rag.eval.retrieval). This keeps the
 *  Phase 0 baseline honest: it measures exactly the retriever the app uses today, not a port.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { BM25Index } from "../lib/bm25";
import type { Corpus } from "../lib/types";

const korpus = JSON.parse(readFileSync("data/corpus.json", "utf8")) as Corpus;
const index = new BM25Index(korpus.chunks);

const faelle = readFileSync("eval/datasets/golden.jsonl", "utf8")
  .split("\n")
  .filter((zeile) => zeile.trim())
  .map((zeile) => JSON.parse(zeile) as { id: string; question: string });

const results: Record<string, { id: string; score: number }[]> = {};
for (const fall of faelle) {
  results[fall.id] = index
    .suchen(fall.question, 25)
    .map((t) => ({ id: t.chunk.id, score: Number(t.score.toFixed(4)) }));
}

mkdirSync("eval/runs", { recursive: true });
writeFileSync(
  "eval/runs/bm25-ts.json",
  JSON.stringify(
    {
      system: "bm25-ts",
      description: "Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, 1 chunk per document",
      corpus_version: korpus.version,
      results,
    },
    null,
    2
  ) + "\n"
);
console.log(`eval/runs/bm25-ts.json: ${faelle.length} Fragen exportiert.`);
