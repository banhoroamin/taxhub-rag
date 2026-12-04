/** Corpus ingestion.
 *
 *  Reads every source document in <repo>/corpus and builds apps/web/data/corpus.json,
 *  which is what the app searches. Run it whenever you add, edit or remove a
 *  source:
 *
 *      npm run ingest
 *
 *  Supported inputs:
 *    .md / .txt   — plain text with a YAML-style front-matter block
 *    .pdf         — text extracted automatically; front-matter is read from a
 *                   sibling .meta file with the same base name
 *
 *  Adding a document is: drop the file in <repo>/corpus, fill in the header, run the
 *  command. No code changes, no redeploy step beyond the normal git push.
 */

import { readFileSync, readdirSync, writeFileSync, existsSync, statSync } from "node:fs";
import { join, extname, basename } from "node:path";
import type { Chunk, Corpus, Tier } from "../lib/types";
import { KORPUS_JSON, KORPUS_QUELLEN } from "./pfade";

const QUELL_ORDNER = KORPUS_QUELLEN;
const ZIEL = KORPUS_JSON;
const GUELTIGE_TIERS: Tier[] = ["gesetz", "verwaltungsanweisung", "kanzlei"];

interface Rohdokument {
  datei: string;
  kopf: Record<string, string>;
  text: string;
}

function frontMatterLesen(inhalt: string, datei: string): { kopf: Record<string, string>; text: string } {
  const treffer = inhalt.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/);
  if (!treffer) {
    throw new Error(`${datei}: kein Front-Matter-Block gefunden. Die Datei muss mit einem "---"-Block beginnen.`);
  }
  const kopf: Record<string, string> = {};
  for (const zeile of treffer[1].split(/\r?\n/)) {
    if (!zeile.trim() || zeile.trimStart().startsWith("#")) continue;
    const pos = zeile.indexOf(":");
    if (pos === -1) continue;
    kopf[zeile.slice(0, pos).trim()] = zeile.slice(pos + 1).trim();
  }
  return { kopf, text: treffer[2].trim() };
}

async function pdfText(pfad: string): Promise<string> {
  try {
    // Optional dependency: only needed if you actually drop PDFs in. The
    // specifier is built at runtime so TypeScript does not try to resolve it at
    // compile time — otherwise the whole build fails for anyone who never
    // installs it.
    const paket = ["pdf", "parse"].join("-");
    const mod = (await import(/* webpackIgnore: true */ paket)) as Record<string, unknown>;
    const parse = ((mod.default ?? mod) as unknown) as (b: Buffer) => Promise<{ text: string }>;
    const { text } = await parse(readFileSync(pfad));
    return text.replace(/\n{3,}/g, "\n\n").trim();
  } catch {
    throw new Error(
      `${pfad}: PDF-Verarbeitung nicht verfügbar. Bitte "npm install pdf-parse" ausführen ` +
        `oder das PDF vorab als .txt speichern.`
    );
  }
}

async function dokumenteLesen(): Promise<Rohdokument[]> {
  if (!existsSync(QUELL_ORDNER)) throw new Error(`Ordner "${QUELL_ORDNER}" fehlt.`);

  const dateien = readdirSync(QUELL_ORDNER)
    .filter((f) => statSync(join(QUELL_ORDNER, f)).isFile())
    .filter((f) => [".md", ".txt", ".pdf"].includes(extname(f).toLowerCase()))
    // Documentation and drafts are not sources. A leading underscore marks a
    // file as work-in-progress so you can park a document without breaking the
    // build.
    .filter((f) => f.toLowerCase() !== "readme.md" && !f.startsWith("_"))
    .sort();

  const docs: Rohdokument[] = [];
  for (const datei of dateien) {
    const pfad = join(QUELL_ORDNER, datei);

    if (extname(datei).toLowerCase() === ".pdf") {
      const metaPfad = join(QUELL_ORDNER, basename(datei, extname(datei)) + ".meta");
      if (!existsSync(metaPfad)) {
        throw new Error(`${datei}: zugehörige Datei ${basename(metaPfad)} mit Front-Matter fehlt.`);
      }
      const { kopf } = frontMatterLesen(readFileSync(metaPfad, "utf8"), metaPfad);
      docs.push({ datei, kopf, text: await pdfText(pfad) });
      continue;
    }

    const { kopf, text } = frontMatterLesen(readFileSync(pfad, "utf8"), datei);
    docs.push({ datei, kopf, text });
  }
  return docs;
}

function pruefen(doc: Rohdokument): Chunk {
  const { kopf, text, datei } = doc;
  const pflicht = ["id", "tier", "werk", "fundstelle", "titel", "quelle"];
  for (const feld of pflicht) {
    if (!kopf[feld]) throw new Error(`${datei}: Pflichtfeld "${feld}" fehlt im Front-Matter.`);
  }
  if (!GUELTIGE_TIERS.includes(kopf.tier as Tier)) {
    throw new Error(`${datei}: tier "${kopf.tier}" ungültig. Erlaubt: ${GUELTIGE_TIERS.join(", ")}.`);
  }
  if (text.length < 50) throw new Error(`${datei}: Inhalt zu kurz (${text.length} Zeichen).`);

  return {
    id: kopf.id,
    tier: kopf.tier as Tier,
    werk: kopf.werk,
    fundstelle: kopf.fundstelle,
    titel: kopf.titel,
    quelle: kopf.quelle,
    stand: kopf.stand ?? "ohne Angabe",
    aliase: (kopf.aliase ?? "")
      .split("|")
      .map((a) => a.trim())
      .filter(Boolean),
    text,
  };
}

async function main() {
  const docs = await dokumenteLesen();
  if (docs.length === 0) throw new Error(`Keine Quelldokumente in "${QUELL_ORDNER}" gefunden.`);

  const chunks = docs.map(pruefen);

  const gesehen = new Set<string>();
  for (const c of chunks) {
    if (gesehen.has(c.id)) throw new Error(`Doppelte ID "${c.id}". IDs müssen eindeutig sein.`);
    gesehen.add(c.id);
  }

  const korpus: Corpus = { version: new Date().toISOString().slice(0, 10), chunks };
  writeFileSync(ZIEL, JSON.stringify(korpus, null, 2) + "\n", "utf8");

  const nach = (t: Tier) => chunks.filter((c) => c.tier === t).length;
  console.log(`\n${ZIEL} geschrieben — Version ${korpus.version}\n`);
  console.log(`  ${chunks.length} Quellen insgesamt`);
  console.log(`    Gesetz:               ${nach("gesetz")}`);
  console.log(`    Verwaltungsanweisung: ${nach("verwaltungsanweisung")}`);
  console.log(`    Kanzleiwissen:        ${nach("kanzlei")}\n`);
  for (const c of chunks) {
    const ohneAliase = c.aliase.length === 0 ? "  ⚠ keine Aliase — schlechtere Trefferquote" : "";
    console.log(`  ${c.id.padEnd(22)} ${String(c.text.length).padStart(6)} Zeichen${ohneAliase}`);
  }
  console.log("");
}

main().catch((e) => {
  console.error(`\nIngestion abgebrochen: ${e instanceof Error ? e.message : e}\n`);
  process.exit(1);
});
