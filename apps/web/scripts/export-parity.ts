/** Export what the TypeScript tokenizer and BM25 produce, the reference for their Python ports.
 *
 *  Writes two committed files into services/rag/tests/fixtures/:
 *  - tokens-ts.json: the tokenizer's word lists, and the tokens of every text BM25 sees
 *    (tests/test_tokenizer_parity.py);
 *  - rankings-ts.json: the best chunks for every golden question, with unrounded scores
 *    (tests/test_bm25_parity.py).
 *  CI regenerates both and fails if one is out of date: after a change to the corpus, the golden
 *  set, the tokenizer or BM25, run `npm run export:parity` and commit them.
 */

import { readFileSync, writeFileSync } from "node:fs";
import {
  ABSATZWOERTER, BAUSTEINE, BEZUGSWOERTER, FALTUNG, FUGEN, GESETZE, GLIEDERUNG, STOPWORTER_LISTE,
  SUFFIX_STUFEN, tokenisieren,
} from "../lib/german";
import { BM25Index } from "../lib/bm25";
import type { Corpus } from "../lib/types";
import { GOLDEN_SET, KORPUS_JSON, RANKINGS_FIXTURE, TOKENS_FIXTURE } from "./pfade";

/** Not in the corpus or the golden set, but where JavaScript and Python regexes differ, plus the
 *  strings of scripts/test-german.ts. Escapes, not characters, for what an editor would hide. */
const EXTRA = [
  "für", "über", "können", "während", "würde", "Gebühr für Beratung", "Gebühr Beratung",
  "40.000 Euro", "25 000 Euro", "100.000 Euro", "1.000.000 Euro",
  "nach Absatz 2 200 000 Euro nicht", "abs. 3 250 euro", "nr. 1 000 euro",
  "29.6.2026", "abschnitt 2.2", "0,25 prozent", "20 km", "§ 13 1234",
  "¹Gesamtumsatz ist", "Gesamtumsatz ist", "verzichtet. ²Der Verzicht", "verzichtet. Der Verzicht",
  "überschritten hat. ²In den 25 000 Euro",
  "25\u00a0000 Euro", "25\u202f000 Euro", "§\u00a019 UStG", "§\ufeff19 UStG", "Absatz\u00a02 200 000 Euro",
  "§ 19\u001cUStG", "§ 19\u0085UStG",  // whitespace for Python's \s, not for JavaScript's
  "§§ 13b Abs. 2 ustg", "§ 19 Abs. 3 UStG", "§ 13B USTG", "§ 4 KStG und § 7 GewStG",
  "§ 19 Absatz 3 UStG", "§ 233a Abs. 2a AO", "§ 14 Absatz 1 Satz 6 Nummer 1 UStG",
  "§ 26a Abs.2 Nr.1 UStG", "§ 4 Abs. 2AO", "§ 19 Absatz UStG", "§ 19 Ab\u017fatz 3 UStG",
  "§ 19\u00a0Absatz\u00a03 UStG", "§ 14 Absatz 4 und 14a UStG",
  "§ 5 Satz 2 AO", "§ 4 Abs. 2und 3", "§19UStG", "§ 5 Satz 2 Abs. 3 Absatz 4 AO", "§ 19 Abs. 2\u212a",
  "\u212aleinunternehmer", "§ 19\u212a", "§ 5 E\u017ftG", "\u017fteuer", "STRASSE und Stra\u1e9ee",
  "§ \u0663 UStG", "\u0663 Euro", "¹²³", "", "   ", "§", "\n\t",
  "Umsatzsteuervoranmeldungsfrist", "Aufbewahrungsfristen", "Kleinunternehmerregelung",
  // The limits of the compound splitter: the shortest rest that is still split, and nine parts,
  // one more than it has rounds for.
  "Steuerzins", "steuer".repeat(9),
  "Absatz 2 200 000 Euro und 30 000 Euro", "1 000 00 Euro", "1234 567 Euro",
];

const korpus = JSON.parse(readFileSync(KORPUS_JSON, "utf8")) as Corpus;
const fragen = readFileSync(GOLDEN_SET, "utf8")
  .split("\n")
  .filter((zeile) => zeile.trim())
  .map((zeile) => JSON.parse(zeile) as { id: string; question: string });

// The three strings of a chunk that lib/bm25.ts tokenises.
const eingaben: [string, string][] = [
  ...fragen.map((f): [string, string] => [`golden:${f.id}`, f.question]),
  ...korpus.chunks.flatMap((c): [string, string][] => [
    [`chunk:${c.id}:text`, c.text],
    [`chunk:${c.id}:title`, `${c.titel} ${c.fundstelle} ${c.werk}`],
    [`chunk:${c.id}:aliases`, c.aliase.join(" ")],
  ]),
  ...EXTRA.map((text, i): [string, string] => [`extra:${i + 1}`, text]),
];

const vokabular = {
  folding: FALTUNG,
  stopwords: STOPWORTER_LISTE,
  suffixes: SUFFIX_STUFEN.map((s) => ({ longer_than: s.laengerAls, endings: s.endungen })),
  compounds: BAUSTEINE,
  linking_morphemes: FUGEN,
  law_abbreviations: GESETZE,
  subdivisions: GLIEDERUNG,
  section_words: ABSATZWOERTER,
  amount_blockers: BEZUGSWOERTER,
};

// One text per line, so a changed rule shows up in git as the lines it changes.
const zeilen = eingaben.map(([source, text]) =>
  JSON.stringify({ source, text, tokens: tokenisieren(text).join(" ") }));
writeFileSync(
  TOKENS_FIXTURE,
  `{\n"vocabulary": ${JSON.stringify(vokabular)},\n"texts": [\n${zeilen.join(",\n")}\n]\n}\n`,
);
console.log(`tokens-ts.json: ${eingaben.length} Texte exportiert.`);

// Unrounded: two scores that only look equal after rounding must keep their order in both.
const TOP = 25;
const index = new BM25Index(korpus.chunks);
const rankings = fragen.map((f) => {
  const treffer = index.suchen(f.question, TOP).map((t) => [t.chunk.id, t.score]);
  return `${JSON.stringify(f.id)}: ${JSON.stringify(treffer)}`;
});
writeFileSync(
  RANKINGS_FIXTURE,
  `{\n"top": ${TOP},\n"rankings": {\n${rankings.join(",\n")}\n}\n}\n`,
);
console.log(`rankings-ts.json: ${fragen.length} Fragen exportiert.`);
