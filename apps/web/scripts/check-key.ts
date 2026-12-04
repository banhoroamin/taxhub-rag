/** Diagnose the API key without printing it.
 *
 *    npm run check-key        (from apps/web)
 *
 *  Reads .env.local directly, so it works whether or not the dev server picked
 *  the variable up — which is itself one of the things that can go wrong.
 */

import { readFileSync, existsSync } from "node:fs";
import { MODELL } from "../lib/modell";

const DATEI = ".env.local";

if (!existsSync(DATEI)) {
  console.error(`\n✗ ${DATEI} nicht gefunden. Sie muss neben package.json liegen.\n`);
  process.exit(1);
}

const zeile = readFileSync(DATEI, "utf8")
  .split(/\r?\n/)
  .find((l) => l.trim().startsWith("ANTHROPIC_API_KEY"));

if (!zeile) {
  console.error(`\n✗ Kein ANTHROPIC_API_KEY in ${DATEI}.\n`);
  process.exit(1);
}

let key = zeile.slice(zeile.indexOf("=") + 1);
const hatteAnfuehrung = /^["']|["']$/.test(key.trim());
const hatteLeerzeichen = key !== key.trim();
key = key.trim().replace(/^["']|["']$/g, "");

console.log("\n--- Schlüssel-Form ---");
console.log(`  Länge:              ${key.length}${key.length < 50 ? "  ← zu kurz, sieht nicht wie ein echter Schlüssel aus" : ""}`);
console.log(`  Präfix:             ${key.slice(0, 11)}…`);
console.log(`  Platzhalter:        ${key.includes("xxxx") ? "JA — noch der Beispielwert!" : "nein"}`);
console.log(`  Anführungszeichen:  ${hatteAnfuehrung ? "JA — bitte entfernen" : "nein"}`);
console.log(`  Leerzeichen:        ${hatteLeerzeichen ? "JA — bitte entfernen" : "nein"}`);

if (!key.startsWith("sk-ant-")) {
  console.error("\n✗ Der Schlüssel beginnt nicht mit 'sk-ant-'. Das ist kein Anthropic-API-Schlüssel.\n");
  process.exit(1);
}

console.log("\n--- Live-Test gegen die API ---");
const r = await fetch("https://api.anthropic.com/v1/messages", {
  method: "POST",
  headers: {
    "x-api-key": key,
    "anthropic-version": "2023-06-01",
    "content-type": "application/json",
  },
  body: JSON.stringify({
    model: MODELL,
    max_tokens: 8,
    messages: [{ role: "user", content: "ping" }],
  }),
});

const text = await r.text();
console.log(`  HTTP ${r.status}`);

if (r.ok) {
  console.log("\n✓ Der Schlüssel funktioniert und es ist Guthaben vorhanden.");
  console.log("  Falls die App trotzdem 401 meldet: Dev-Server neu starten.\n");
  process.exit(0);
}

let typ = "unbekannt";
let nachricht = text.slice(0, 300);
try {
  const j = JSON.parse(text);
  typ = j.error?.type ?? typ;
  nachricht = j.error?.message ?? nachricht;
} catch {}

console.log(`  Typ:      ${typ}`);
console.log(`  Meldung:  ${nachricht}`);

console.log("\n--- Diagnose ---");
if (r.status === 400 && /credit balance/i.test(nachricht)) {
  console.log("  → GUTHABEN. Der Schlüssel ist gültig, das Konto hat kein Guthaben.");
  console.log("    console.anthropic.com → Plans & Billing → Guthaben aufladen.");
} else if (r.status === 401) {
  console.log("  → AUTHENTIFIZIERUNG. Der Schlüssel wurde abgelehnt, unabhängig vom Guthaben.");
  console.log("    Prüfen: Schlüssel widerrufen? Aus einer anderen Organisation? Beim Kopieren");
  console.log("    unvollständig übernommen? Neuen Schlüssel erzeugen und ersetzen.");
} else if (r.status === 404) {
  console.log(`  → MODELL. Der Schlüssel ist gültig, aber ${MODELL} ist nicht freigeschaltet.`);
} else if (r.status === 429) {
  console.log("  → RATENLIMIT.");
}
console.log("");
process.exit(1);
