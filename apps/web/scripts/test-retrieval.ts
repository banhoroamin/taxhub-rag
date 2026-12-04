import { readFileSync } from "node:fs";
import { BM25Index } from "../lib/bm25";
import type { Corpus } from "../lib/types";
import { KORPUS_JSON } from "./pfade";

const korpus = JSON.parse(readFileSync(KORPUS_JSON, "utf8")) as Corpus;
const index = new BM25Index(korpus.chunks);

// Realistic inbound Mandanten questions, with the chunk we EXPECT to win.
const faelle: { frage: string; erwartet: string | null }[] = [
  { frage: "Ich habe letztes Jahr 20.000 Euro Umsatz gemacht. Muss ich Umsatzsteuer ausweisen?", erwartet: "UStG-19" },
  { frage: "Bis wann muss ich als Kleinunternehmer auf die Regelbesteuerung optieren?", erwartet: "UStG-19" },
  { frage: "Wie lange muss ich meine Buchungsbelege aufbewahren?", erwartet: "HGB-257" },
  { frage: "Kann ich meine Rechnungen digital archivieren statt in Papierform?", erwartet: "HGB-257" },
  { frage: "Wann muss meine Steuererklärung beim Finanzamt sein, wenn Sie mich beraten?", erwartet: "AO-149" },
  { frage: "Das Finanzamt hat eine Vorabanforderung geschickt. Wie viel Zeit habe ich?", erwartet: "AO-149" },
  { frage: "Was kostet mich eine Erstberatung bei Ihnen?", erwartet: "KANZLEI-HONORAR-01" },
  { frage: "Ich wechsle den Steuerberater. Welche Unterlagen brauchen Sie von mir?", erwartet: "KANZLEI-ONBOARD-01" },
  { frage: "Ich rufe an, weil ich eine Prüfungsanordnung bekommen habe. Wann meldet sich jemand?", erwartet: "KANZLEI-ANNAHME-01" },
  { frage: "Wir haben eine Frist verpasst. Was passiert jetzt intern?", erwartet: "KANZLEI-FRIST-01" },
  // Must NOT retrieve anything meaningful — out of corpus.
  { frage: "Wie lange ist die Kündigungsfrist meines Arbeitsvertrags?", erwartet: null },
  { frage: "Welches Bußgeld droht bei 20 km/h zu schnell innerorts?", erwartet: null },
];

let treffer = 0;
let abgelehnt = 0;
const SCHWELLE = 0.35; // normalised relevance floor for the refusal gate

console.log("\n=== TaxHub Retrieval-Test ===\n");
for (const { frage, erwartet } of faelle) {
  const roh = index.suchen(frage, 25);
  const norm = index.normalisieren(roh);
  const top = norm[0];
  const zweit = norm[1];

  // absolute confidence: is the best raw score meaningful at all?
  const absolut = roh[0]?.score ?? 0;
  const bestanden = erwartet === null
    ? absolut < 4.0
    : top?.chunk.id === erwartet;

  if (erwartet === null && absolut < 4.0) abgelehnt++;
  if (bestanden) treffer++;

  console.log(`${bestanden ? "PASS" : "FAIL"}  ${frage}`);
  console.log(`      erwartet: ${erwartet ?? "(Ablehnung)"}`);
  console.log(`      top1: ${top?.chunk.id ?? "-"} (roh ${absolut.toFixed(2)}, norm ${(top?.score ?? 0).toFixed(2)})`
    + `  top2: ${zweit?.chunk.id ?? "-"} (norm ${(zweit?.score ?? 0).toFixed(2)})`);
  console.log("");
}
console.log(`Ergebnis: ${treffer}/${faelle.length} bestanden. Ablehnungen korrekt: ${abgelehnt}/2.\n`);
