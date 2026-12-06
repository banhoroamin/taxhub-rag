/** Where a citation links to: the section in its source, not the top of the page (ADR 0011).
 *
 *  Mirrors services/rag/rag/ingest/links.py (`section_url`); the parity test compares the link
 *  of every chunk. Three mechanisms:
 *    - an anchor the page has (dejure.org: "#Abs3"),
 *    - a text fragment for pages without anchors (gesetze-im-internet.de): from the label "(2)"
 *      to the next words, "#:~:text=%282%29,der%20Unternehmer%20eine"; the browser scrolls there
 *      and highlights it,
 *    - a PDF page ("#page=12"), from the "seiten" field the PDF import writes.
 *  A source that is not a web address ("intern") has no link. */

/** Mirrors [[links]] in services/rag/domains/steuer/pack.toml. */
const REGELN: Record<string, { anker?: string; textfragment?: boolean }> = {
  "dejure.org": { anker: "Abs{n}" },
  "www.gesetze-im-internet.de": { textfragment: true },
};

/** Words after the first one that end a text fragment (FRAGMENT_WORDS in links.py). */
const FRAGMENT_WOERTER = 3;
const HOCHZAHL = /^[⁰¹²³⁴⁵⁶⁷⁸⁹]/;

/** Percent-encode everything but letters, digits and "_.~"; a text fragment gives "-", "," and
 *  "&" a meaning, and encodeURIComponent keeps "-" and "()". Same rule as `encode` in links.py. */
export function kodieren(text: string): string {
  let aus = "";
  for (const zeichen of text) {
    if (/^[A-Za-z0-9_.~]$/.test(zeichen)) {
      aus += zeichen;
    } else {
      for (const byte of new TextEncoder().encode(zeichen)) {
        aus += "%" + byte.toString(16).toUpperCase().padStart(2, "0");
      }
    }
  }
  return aus;
}

export function istWebadresse(url: string): boolean {
  return url.startsWith("https://") || url.startsWith("http://");
}

/** "1=3 | 5=4" → [["1", 3], ["5", 4]]: section 1 starts on page 3, section 5 on page 4. */
export function seitenLesen(roh: string, datei: string): [string, number][] {
  const seiten: [string, number][] = [];
  for (const eintrag of roh.split("|").map((e) => e.trim()).filter(Boolean)) {
    const pos = eintrag.indexOf("=");
    const abschnitt = pos === -1 ? "" : eintrag.slice(0, pos).trim();
    const seite = pos === -1 ? "" : eintrag.slice(pos + 1).trim();
    if (!abschnitt || !/^\d+$/.test(seite) || Number(seite) < 1) {
      throw new Error(`${datei}: Seitenangabe "${eintrag}" hat nicht die Form "Abschnitt=Seite".`);
    }
    if (seiten.length > 0 && Number(seite) < seiten[seiten.length - 1][1]) {
      throw new Error(`${datei}: Seitenangabe "${eintrag}" geht eine Seite zurück.`);
    }
    seiten.push([abschnitt, Number(seite)]);
  }
  if (new Set(seiten.map(([a]) => a)).size < seiten.length) {
    throw new Error(`${datei}: ein Abschnitt steht zweimal in den Seitenangaben.`);
  }
  return seiten;
}

export interface Dokumentlink {
  datei: string;
  quelle: string;
  text: string;
  seiten: [string, number][];
}

export interface Abschnittsstelle {
  label: string;
  /** The label as the section starts with it: "(2)". */
  labelText: string;
  /** Where labelText is in the document. */
  labelBei: number;
  /** The section after the label. */
  rest: string;
  /** All section labels of the document, in order. */
  reihenfolge: string[];
}

function seiteVon(doc: Dokumentlink, label: string, reihenfolge: string[]): number {
  const unbekannt = doc.seiten.map(([a]) => a).filter((a) => !reihenfolge.includes(a));
  if (unbekannt.length > 0) {
    throw new Error(`${doc.datei}: Seitenangaben für ${unbekannt.join(", ")}, die keine Abschnitte sind.`);
  }
  let seite = doc.seiten[0][1];
  for (const [abschnitt, s] of doc.seiten) {
    if (reihenfolge.indexOf(abschnitt) > reihenfolge.indexOf(label)) break;
    seite = s;
  }
  return seite;
}

function textfragment(doc: Dokumentlink, stelle: Abschnittsstelle): string {
  if (doc.text.indexOf(stelle.labelText) !== stelle.labelBei) {
    throw new Error(
      `${doc.datei}: "${stelle.labelText}" steht vor seinem Abschnitt, ein Textfragment würde dort anhalten.`
    );
  }
  const woerter = stelle.rest.split("\n", 1)[0].split(/\s+/).filter(Boolean);
  const ende: string[] = [];
  for (const wort of woerter.slice(1, 1 + FRAGMENT_WOERTER)) {
    if (HOCHZAHL.test(wort)) break; // the next sentence: its number is glued to its first word
    ende.push(wort);
  }
  let fragment = kodieren(stelle.labelText);
  if (ende.length > 0) fragment += "," + kodieren(ende.join(" "));
  return `:~:text=${fragment}`;
}

/** The link of one section (`stelle`), or of the whole document (null). */
export function abschnittslink(doc: Dokumentlink, stelle: Abschnittsstelle | null): string | null {
  if (!istWebadresse(doc.quelle)) return null;
  if (stelle === null) return doc.quelle;
  if (doc.seiten.length > 0) return `${doc.quelle}#page=${seiteVon(doc, stelle.label, stelle.reihenfolge)}`;
  const regel = REGELN[new URL(doc.quelle).hostname];
  if (!regel) return doc.quelle;
  if (regel.anker) return `${doc.quelle}#${regel.anker.replace("{n}", stelle.label)}`;
  return `${doc.quelle}#${textfragment(doc, stelle)}`;
}
