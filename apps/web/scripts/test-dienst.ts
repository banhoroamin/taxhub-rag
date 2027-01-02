/** What the page gets from the service, and what it gets when the service fails.
 *  Run: npm run test:dienst. No model and no network: a small server plays the service, with the
 *  example answers that services/rag/tests/test_api.py compares with the real one. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { beantworten, dokument } from "../lib/antworten";
import { antwortHolen, DienstFehler, dokumentHolen, einstellungen } from "../lib/dienst";
import { einordnen } from "../lib/einordnung";
import { auszug } from "../lib/extraktiv";
import { REPO_ROOT } from "./pfade";

const BEISPIELE = JSON.parse(
  readFileSync(join(REPO_ROOT, "services/rag/tests/fixtures/service-answers.json"), "utf8"),
);
const FRAGE = "Wie hoch ist die Grenze für Kleinunternehmer?";
/** Answered by an internal section, KANZLEI-FRIST-01#2.1. */
const INTERNE_FRAGE = "Welche interne Vorfrist gilt bei einer verpassten Frist?";
const SCHLUESSEL = "ein-schluessel-nur-fuer-tests";

let status = 200;
let koerper = "";
let verzoegerung = 0;
let letzte = { pfad: "", kopf: "" as string | undefined, daten: "" };
const server = createServer((req, res) => {
  let daten = "";
  req.on("data", (teil) => (daten += teil));
  req.on("end", () => {
    letzte = { pfad: req.url ?? "", kopf: req.headers.authorization, daten };
    setTimeout(() => res.writeHead(status).end(koerper), verzoegerung);
  });
});
await new Promise<void>((fertig) => server.listen(0, "127.0.0.1", fertig));
const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
const ENV = { TAXHUB_SERVICE_URL: url, TAXHUB_STAFF_KEY: SCHLUESSEL };

function dienst(inhalt: unknown, code = 200): void {
  status = code;
  koerper = typeof inhalt === "string" ? inhalt : JSON.stringify(inhalt);
}
const mit = (aenderung: object) => ({ ...BEISPIELE.answer, ...aenderung });

const warnungen: string[] = [];
console.warn = (...teile: unknown[]) => void warnungen.push(teile.join(" "));

const tests: [string, () => Promise<void> | void][] = [
  ["eine Antwort besteht aus Aussagen mit ihren Quellen", async () => {
    dienst(BEISPIELE.answer);
    const a = await beantworten(FRAGE, ENV);
    assert.equal(a.status, "beantwortet");
    assert.deepEqual(a.aussagen.map((x) => x.quellen), [["UStG-19#abs1"], ["UStG-19#abs1", a.quellen[1].id]]);
    assert.equal(a.quellen[0].fundstelle, "§ 19 Abs. 1 UStG");
    assert.equal(a.quellen[0].dokumentId, "UStG-19");
    assert.deepEqual([a.verworfeneZitate, a.entfernteAussagen], [["ERFUNDEN-1#abs1"], 1]);
    assert.deepEqual([a.diagnostik.herkunft, a.hinweis], ["dienst", undefined]);
    assert.deepEqual(letzte, { pfad: "/answer", kopf: `Bearer ${SCHLUESSEL}`, daten: JSON.stringify({ question: FRAGE }) });
  }],
  ["ohne Schlüssel fragt die App als Mandant", async () => {
    dienst(BEISPIELE.answer);
    await beantworten(FRAGE, { TAXHUB_SERVICE_URL: url });
    assert.equal(letzte.kopf, undefined);
  }],
  ["eine Ablehnung wird eskaliert, ohne jede Aussage", async () => {
    dienst(mit({ status: "refused", claims: [], invented: [] }));
    const a = await beantworten(FRAGE, ENV);
    assert.deepEqual([a.status, a.aussagen], ["eskalation", []]);
    assert.ok(a.eskalationsgrund);
  }],
  ["eine Aussage mit fremder Quelle erscheint nicht", async () => {
    dienst(mit({ claims: [{ text: "Falsch.", sources: ["NIE-GEHOERT#abs1"] }], invented: [], removed: 0 }));
    const a = await beantworten(FRAGE, ENV);
    assert.deepEqual([a.status, a.aussagen, a.verworfeneZitate], ["eskalation", [], ["NIE-GEHOERT#abs1"]]);
    assert.equal(a.entfernteAussagen, 1);
  }],
  ["ohne Sprachmodell gibt es Fundstellen und keine Aussage", async () => {
    dienst(mit({ status: "passages", claims: [], model: null }));
    const a = await beantworten("Was zählt zum Gesamtumsatz?", ENV);
    assert.deepEqual([a.status, a.aussagen, a.diagnostik.herkunft], ["fundstellen", [], "dienst"]);
    assert.ok(a.hinweis && a.quellen[0].auszug);
    assert.equal(a.eskalationsgrund, undefined);
  }],
  ["jeder Fehler des Dienstes führt zu Fundstellen", async () => {
    const faelle: [string, number][] = [
      ["<html>Fehler</html>", 200], ["", 200], ["null", 200], ["{}", 200], ["{}", 404], ["{}", 422], ["{}", 500],
      [JSON.stringify(mit({ claims: [{ text: "x" }] })), 200],
      [JSON.stringify(mit({ passages: [{ id: "UStG-19#abs1" }] })), 200],
    ];
    for (const [inhalt, code] of faelle) {
      dienst(inhalt, code);
      const a = await beantworten(FRAGE, ENV);
      assert.deepEqual([a.status, a.aussagen, a.diagnostik.herkunft], ["fundstellen", [], "app"], `${code} ${inhalt.slice(0, 40)}`);
      assert.equal(a.quellen[0].dokumentId, "UStG-19");
      assert.ok(a.hinweis);
    }
  }],
  ["ein ausgeschalteter und ein langsamer Dienst werden unterschieden", async () => {
    await assert.rejects(antwortHolen(FRAGE, { url: "http://127.0.0.1:9", schluessel: null, wartezeit: 500 }), { grund: "aus" });
    dienst(BEISPIELE.answer);
    verzoegerung = 300;
    await assert.rejects(antwortHolen(FRAGE, { url, schluessel: null, wartezeit: 50 }), { grund: "langsam" });
    verzoegerung = 0;
  }],
  ["der Ersatz zeigt Internes nur mit einem gültigen Schlüssel", async () => {
    const internes = async (env: Record<string, string>) =>
      (await beantworten(INTERNE_FRAGE, env)).quellen.some((q) => q.dokumentId === "KANZLEI-FRIST-01");
    dienst("{}", 500);
    assert.equal(await internes(ENV), true);
    assert.equal(await internes({ TAXHUB_SERVICE_URL: url }), false);
    assert.equal((await dokument("KANZLEI-FRIST-01", ENV))?.abschnitte.length, 5);
    assert.equal(await dokument("KANZLEI-FRIST-01", { TAXHUB_SERVICE_URL: url }), null);
    dienst("{}", 401);
    assert.equal(await internes(ENV), false);
    assert.equal(await dokument("KANZLEI-FRIST-01", ENV), null);
  }],
  ["ein Dokument kommt ganz, vom Dienst oder aus der App", async () => {
    dienst(BEISPIELE.document);
    const vomDienst = await dokument("UStG-19", ENV);
    assert.equal(letzte.pfad, "/documents/UStG-19");
    dienst("", 500);
    assert.deepEqual(await dokument("UStG-19", ENV), vomDienst);
    dienst("{}", 404);
    assert.equal(await dokument("UStG-19", ENV), null);
    await dokumentHolen("../health", einstellungen(ENV));
    assert.equal(letzte.pfad, "/documents/..%2Fhealth");
  }],
  ["eine Frage geht verschlüsselt oder gar nicht über ein Netz", () => {
    for (const falsch of ["http://example.org", "ftp://localhost", "kein-url"]) {
      assert.throws(() => einstellungen({ TAXHUB_SERVICE_URL: falsch }), DienstFehler);
    }
    for (const gut of ["https://example.org/", "http://localhost:8000", "http://[::1]:8000"]) {
      assert.ok(einstellungen({ TAXHUB_SERVICE_URL: gut }));
    }
    assert.equal(einstellungen({}).url, "http://127.0.0.1:8000");
  }],
  ["ein Auszug folgt dem Text und zeigt, wo etwas fehlt", () => {
    const erster = "Die Rechnung muss zehn Jahre lang aufbewahrt werden.";
    const mitte = "Dieser Satz handelt von etwas vollkommen anderem als der Frage.";
    const letzter = "Eine Rechnung und jeder Beleg bleiben dabei lesbar im Betrieb.";
    const text = `${erster} ${mitte} ${letzter}`;
    assert.equal(auszug(text, "Rechnung Beleg"), `${erster} … ${letzter}`);
    assert.equal(auszug(text, "Hundefutter"), undefined);
  }],
  ["Stichwörter ordnen ein, und 'August' ist keine Umsatzsteuer", () => {
    assert.equal(einordnen("Ich habe im August mit Verlust verkauft.").kategorie, "Sonstiges");
    assert.equal(einordnen("Muss ich USt zahlen?").kategorie, "Umsatzsteuer");
    assert.equal(einordnen("Das Finanzamt hat eine Betriebsprüfung angekündigt.").dringlichkeit, "hoch");
  }],
  ["im Protokoll steht nie die Frage", () => {
    assert.ok(warnungen.length > 0);
    assert.ok(!warnungen.join().includes("Kleinunternehmer") && !warnungen.join().includes("verpasst"));
    assert.ok(!warnungen.join().includes(SCHLUESSEL));
  }],
];

let fehler = 0;
for (const [name, test] of tests) {
  try {
    await test();
    console.log(`PASS  ${name}`);
  } catch (e) {
    fehler++;
    console.log(`FAIL  ${name}\n      ${(e as Error).message}`);
  }
}
server.close();
console.log(fehler ? `\n${fehler} Test(s) fehlgeschlagen.` : "\nAlle Tests bestanden.");
process.exit(fehler ? 1 : 0);
