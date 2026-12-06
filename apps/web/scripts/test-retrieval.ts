/** Smoke test of the demo script (CLAUDE.md) against the BM25 index the app uses.
 *  Run: npm run test:retrieval. Exits 1 if a demo question loses its document.
 *
 *  The questions and their expected documents come from the golden set, never from this file:
 *  an earlier version kept its own labels, which drifted from the reviewed set (it expected an
 *  internal handbook passage for a client, the leak q042 tests against). Retrieval quality as a
 *  whole is measured by `make eval-retrieval`; this script only guards the demo.
 *
 *  The out-of-corpus question is not judged here. Refusal is decided by the model over the
 *  retrieved candidates and verified server-side, not by a score threshold: on the golden set, a
 *  threshold strict enough to refuse every out-of-corpus question would also refuse more than
 *  half of the answerable ones (eval/reports). Its candidates are printed for information. */

import { readFileSync } from "node:fs";
import { BM25Index } from "../lib/bm25";
import type { Corpus } from "../lib/types";
import { GOLDEN_SET, KORPUS_JSON } from "./pfade";

/** Demo script: 1. answer from § 19 UStG, 2. correct the false premise, 3. refuse and escalate. */
const DEMO = ["q001", "q050", "q054"];

interface Fall {
  id: string;
  question: string;
  expected_docs?: string[];
}

const korpus = JSON.parse(readFileSync(KORPUS_JSON, "utf8")) as Corpus;
const index = new BM25Index(korpus.chunks);
const faelle = new Map(
  readFileSync(GOLDEN_SET, "utf8")
    .split("\n")
    .filter((zeile) => zeile.trim())
    .map((zeile) => JSON.parse(zeile) as Fall)
    .map((fall) => [fall.id, fall] as const),
);

let fehler = 0;
console.log("\n=== TaxHub Retrieval-Test (Demo) ===\n");
for (const id of DEMO) {
  const fall = faelle.get(id);
  if (!fall) {
    console.log(`FAIL  ${id}: nicht im Golden Set`);
    fehler++;
    continue;
  }
  const top = index.suchen(fall.question, 3);
  const erwartet = fall.expected_docs ?? [];
  const liste = top.map((t) => `${t.chunk.id} (${t.score.toFixed(2)})`).join(", ");
  if (erwartet.length === 0) {
    console.log(`INFO  ${id} ${fall.question}`);
    console.log(`      nicht im Korpus: Ablehnung entscheidet das Modell. Kandidaten: ${liste}\n`);
    continue;
  }
  const bestanden = erwartet.includes(top[0]?.chunk.dokumentId ?? "");
  if (!bestanden) fehler++;
  console.log(`${bestanden ? "PASS" : "FAIL"}  ${id} ${fall.question}`);
  console.log(`      erwartet: ${erwartet.join(", ")}  top3: ${liste}\n`);
}
console.log(fehler ? `${fehler} Demo-Frage(n) fehlgeschlagen.` : "Demo-Fragen bestanden.");
process.exit(fehler ? 1 : 0);
