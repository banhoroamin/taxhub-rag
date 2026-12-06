/** Corpus ingestion.
 *
 *  Reads every source document in <repo>/corpus, cuts it into sections (one chunk
 *  per Absatz of a statute, one per numbered section of the firm handbook) and
 *  builds apps/web/data/corpus.json, which is what the app searches. Run it
 *  whenever you add, edit or remove a source:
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

import { createHash } from "node:crypto";
import { readFileSync, readdirSync, writeFileSync, existsSync, statSync } from "node:fs";
import { join, extname, basename } from "node:path";
import { abschnittslink, seitenLesen, type Abschnittsstelle } from "../lib/abschnittslink";
import { saetze, SATZ_TIERS } from "../lib/saetze";
import type { Chunk, Corpus, Sichtbarkeit, Tier } from "../lib/types";
import { KORPUS_JSON, KORPUS_QUELLEN } from "./pfade";

const QUELL_ORDNER = KORPUS_QUELLEN;
const ZIEL = KORPUS_JSON;
const GUELTIGE_TIERS: Tier[] = ["gesetz", "verwaltungsanweisung", "kanzlei"];

/* The rules below mirror services/rag/domains/steuer/pack.toml ([visibility.default] and
 * [[chunking.markers]]). services/rag/tests/test_ingest_parity.py compares both outputs chunk by
 * chunk: change one, change the other. */

/** ADR 0006, fail closed: firm documents are internal unless a section is listed as public. */
const STANDARD_SICHTBARKEIT: Record<Tier, Sichtbarkeit> = {
  gesetz: "public",
  verwaltungsanweisung: "public",
  kanzlei: "internal",
};

interface Marker {
  /** Finds the start of each section: named group `n` is its label, an optional group `heading` its heading. */
  muster: RegExp;
  id: (label: string) => string;
  /** Citation of the section, or null if the document citation has an unexpected shape. */
  fundstelle: (dokument: string, label: string) => string | null;
}

const MARKER: Partial<Record<Tier, Marker>> = {
  // "(3) ..." at the start of a line, possibly indented after a numbered list.
  gesetz: {
    muster: /^[ \t]*\((?<n>\d+[a-z]?)\)[ \t]/gm,
    id: (n) => `abs${n}`,
    fundstelle: (f, n) => {
      const m = f.match(/^(.+?)\s+(\S+)$/); // "§ 19 UStG" → "§ 19 Abs. 3 UStG"
      return m ? `${m[1]} Abs. ${n} ${m[2]}` : null;
    },
  },
  // "2.2 Beratene Fälle" on its own line.
  kanzlei: {
    muster: /^(?<n>\d+\.\d+)[ \t]+(?<heading>\S.*)$/gm,
    id: (n) => n,
    fundstelle: (f, n) => {
      const m = f.match(/^([^,]+)/); // "Kanzlei-Handbuch, Abschnitt 2: …" → "…, Abschnitt 2.2"
      return m ? `${m[1]}, Abschnitt ${n}` : null;
    },
  },
  // Margin numbers of a BMF-Schreiben ("76 Werden ...", "6a Eine Datei ..." inserted by a later
  // letter), with the section headings right above ("II. ...", "2.1. ...", "2.1.1 ...").
  verwaltungsanweisung: {
    muster: /^(?<heading>(?:(?:[IVX]+\.|\d+\.(?:\d+(?:\.\d+)*\.?)?) [^\n]*\n)*)(?<n>\d{1,3}[a-z]?) /gm,
    id: (n) => `rz${n}`,
    fundstelle: (f, n) => `${f} Rz. ${n}`, // "GoBD" → "GoBD Rz. 76"
  },
};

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

interface Kopfdaten {
  id: string;
  tier: Tier;
  werk: string;
  fundstelle: string;
  titel: string;
  quelle: string;
  stand: string;
  aliase: string[];
  oeffentlich: string[];
  /** PDF page where a section starts ("seiten: 1=3 | 5=4"). */
  seiten: [string, number][];
}

function pruefen(doc: Rohdokument): Kopfdaten {
  const { kopf, text, datei } = doc;
  const pflicht = ["id", "tier", "werk", "fundstelle", "titel", "quelle"];
  for (const feld of pflicht) {
    if (!kopf[feld]) throw new Error(`${datei}: Pflichtfeld "${feld}" fehlt im Front-Matter.`);
  }
  if (!GUELTIGE_TIERS.includes(kopf.tier as Tier)) {
    throw new Error(`${datei}: tier "${kopf.tier}" ungültig. Erlaubt: ${GUELTIGE_TIERS.join(", ")}.`);
  }
  if (text.length < 50) throw new Error(`${datei}: Inhalt zu kurz (${text.length} Zeichen).`);

  const liste = (roh: string | undefined) =>
    (roh ?? "")
      .split("|")
      .map((a) => a.trim())
      .filter(Boolean);
  const tier = kopf.tier as Tier;
  const oeffentlich = liste(kopf.oeffentliche_abschnitte);
  if (oeffentlich.length > 0 && STANDARD_SICHTBARKEIT[tier] === "public") {
    throw new Error(`${datei}: "oeffentliche_abschnitte" gesetzt, aber tier "${tier}" ist ohnehin öffentlich.`);
  }

  return {
    id: kopf.id,
    tier,
    werk: kopf.werk,
    fundstelle: kopf.fundstelle,
    titel: kopf.titel,
    quelle: kopf.quelle,
    stand: kopf.stand ?? "ohne Angabe",
    aliase: liste(kopf.aliase),
    oeffentlich,
    seiten: seitenLesen(kopf.seiten ?? "", datei),
  };
}

/** [start, end) without surrounding whitespace. Offsets are UTF-16 units in JavaScript and code
 *  points in Python; they agree as long as the corpus has no characters outside the BMP. */
function ohneRand(text: string, start: number, ende: number): [number, number] {
  const stueck = text.slice(start, ende);
  return [start + (stueck.length - stueck.trimStart().length), start + stueck.trimEnd().length];
}

function zerteilen(doc: Rohdokument, k: Kopfdaten): Chunk[] {
  const chunk = (
    abschnitt: string | null,
    label: string | null,
    fundstelle: string,
    ueberschrift: string | null,
    [start, ende]: [number, number],
    stelle: Abschnittsstelle | null
  ): Chunk => {
    const text = doc.text.slice(start, ende);
    let saetzeImText: [number, number][] = [];
    if (SATZ_TIERS.has(k.tier)) {
      try {
        saetzeImText = saetze(text);
      } catch (fehler) {
        // A wrong number would be a wrong citation ("Satz 3" for what is Satz 4).
        throw new Error(`${doc.datei}, Abschnitt ${abschnitt}: ${(fehler as Error).message}`);
      }
    }
    const offen = STANDARD_SICHTBARKEIT[k.tier] === "public" || (label !== null && k.oeffentlich.includes(label));
    return {
      id: abschnitt ? `${k.id}#${abschnitt}` : k.id,
      dokumentId: k.id,
      abschnitt,
      tier: k.tier,
      werk: k.werk,
      fundstelle,
      titel: k.titel,
      ueberschrift,
      text,
      zeichen: [start, ende],
      sichtbarkeit: offen ? "public" : "internal",
      hash: createHash("sha256").update(text, "utf8").digest("hex").slice(0, 16),
      saetze: saetzeImText,
      quelle: k.quelle,
      url: abschnittslink({ datei: doc.datei, quelle: k.quelle, text: doc.text, seiten: k.seiten }, stelle),
      stand: k.stand,
      aliase: k.aliase,
    };
  };

  const marker = MARKER[k.tier];
  const anfaenge = marker ? [...doc.text.matchAll(marker.muster)] : [];
  if (!marker || anfaenge.length === 0) {
    if (k.oeffentlich.length > 0) {
      throw new Error(`${doc.datei}: öffentliche Abschnitte angegeben, aber keine Abschnittsmarken gefunden.`);
    }
    return [chunk(null, null, k.fundstelle, null, ohneRand(doc.text, 0, doc.text.length), null)];
  }

  const chunks: Chunk[] = [];
  const vorspann = ohneRand(doc.text, 0, anfaenge[0].index!);
  if (vorspann[1] > vorspann[0]) chunks.push(chunk("intro", null, k.fundstelle, null, vorspann, null));

  const reihenfolge = anfaenge.map((m) => m.groups!.n);

  anfaenge.forEach((m, i) => {
    const label = m.groups!.n;
    const ende = i + 1 < anfaenge.length ? anfaenge[i + 1].index! : doc.text.length;
    const fundstelle = marker.fundstelle(k.fundstelle, label);
    if (fundstelle === null) {
      throw new Error(`${doc.datei}: Fundstelle "${k.fundstelle}" passt nicht zum Abschnittsschema von tier ${k.tier}.`);
    }
    const ueberschrift = m.groups!.heading?.trim() || null;
    const eroeffnung = m[0];
    const stelle: Abschnittsstelle = {
      label,
      labelText: eroeffnung.trim(),
      labelBei: m.index! + eroeffnung.length - eroeffnung.trimStart().length,
      rest: doc.text.slice(m.index! + eroeffnung.length, ende),
      reihenfolge,
    };
    chunks.push(chunk(marker.id(label), label, fundstelle, ueberschrift, ohneRand(doc.text, m.index!, ende), stelle));
  });

  const ids = chunks.map((c) => c.id);
  const doppelt = [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))];
  if (doppelt.length > 0) throw new Error(`${doc.datei}: doppelte Abschnitte ${doppelt.join(", ")}.`);

  const labels = new Set(anfaenge.map((m) => m.groups!.n));
  const fehlend = k.oeffentlich.filter((a) => !labels.has(a));
  if (fehlend.length > 0) {
    throw new Error(`${doc.datei}: öffentliche Abschnitte ${fehlend.join(", ")} existieren nicht im Text.`);
  }
  return chunks;
}

async function main() {
  const docs = await dokumenteLesen();
  if (docs.length === 0) throw new Error(`Keine Quelldokumente in "${QUELL_ORDNER}" gefunden.`);

  const kopfdaten = docs.map(pruefen);
  const gesehen = new Set<string>();
  for (const k of kopfdaten) {
    if (gesehen.has(k.id)) throw new Error(`Doppelte ID "${k.id}". IDs müssen eindeutig sein.`);
    gesehen.add(k.id);
  }
  const chunks = docs.flatMap((d, i) => zerteilen(d, kopfdaten[i]));

  const korpus: Corpus = { version: new Date().toISOString().slice(0, 10), dokumente: docs.length, chunks };
  writeFileSync(ZIEL, JSON.stringify(korpus, null, 2) + "\n", "utf8");

  const nach = (t: Tier) => kopfdaten.filter((k) => k.tier === t).length;
  console.log(`\n${ZIEL} geschrieben — Version ${korpus.version}\n`);
  console.log(`  ${docs.length} Quellen, ${chunks.length} Abschnitte`);
  console.log(`    Gesetz:               ${nach("gesetz")}`);
  console.log(`    Verwaltungsanweisung: ${nach("verwaltungsanweisung")}`);
  console.log(`    Kanzleiwissen:        ${nach("kanzlei")}\n`);
  for (const k of kopfdaten) {
    const eigene = chunks.filter((c) => c.dokumentId === k.id);
    const intern = eigene.filter((c) => c.sichtbarkeit === "internal").length;
    const ohneAliase = k.aliase.length === 0 ? "  ⚠ keine Aliase — schlechtere Trefferquote" : "";
    console.log(
      `  ${k.id.padEnd(22)} ${String(eigene.length).padStart(3)} Abschnitte, davon intern ${intern}${ohneAliase}`
    );
  }
  console.log("");
}

main().catch((e) => {
  console.error(`\nIngestion abgebrochen: ${e instanceof Error ? e.message : e}\n`);
  process.exit(1);
});
