/** Extractive fallback — runs with NO model call and NO API key.
 *
 *  Design decision worth stating plainly: this mode never *asserts* an answer.
 *  It surfaces the passages from the knowledge base that best match the request
 *  and says so. That is deliberate. A reliable refusal gate needs semantic
 *  judgement, and measured on this corpus a raw BM25 threshold cannot separate a
 *  genuine in-corpus question (score 0.78) from an out-of-corpus one (score
 *  2.76). Rather than ship a refusal gate that is wrong in both directions, the
 *  fallback declines to make claims at all and presents sources for a human to
 *  read. Being a source finder is honest; being a bad oracle is not.
 *
 *  Its purpose is resilience: if the API key is missing, rate-limited or out of
 *  credit, the live demo degrades to something still useful instead of an error.
 */

import { index } from "./corpus";
import { tokenisieren } from "./german";
import type { AskResponse, Kategorie, Zitat } from "./types";

const KATEGORIE_REGELN: { kategorie: Kategorie; muster: RegExp }[] = [
  { kategorie: "Umsatzsteuer", muster: /umsatzsteuer|vorsteuer|kleinunternehm|rechnung|reverse charge|ust|mehrwertsteuer/i },
  { kategorie: "Aufbewahrung & GoBD", muster: /aufbewahr|archiv|gobd|beleg|unterlagen vernicht|digitalisier/i },
  { kategorie: "Fristen & Verfahren", muster: /frist|abgabe|versp[äa]t|erkl[äa]rung|finanzamt|bescheid|einspruch|pr[üu]fung|zuschlag/i },
  { kategorie: "Gewinnermittlung & Abschreibung", muster: /abschreib|gewinn|investition|anschaffung|wirtschaftsgut|betriebsausgab/i },
  { kategorie: "Kanzleiorganisation", muster: /honorar|kosten|geb[üu]hr|mandat|vollmacht|termin|onboarding|wechsel/i },
];

const DRINGEND = /pr[üu]fungsanordnung|betriebspr[üu]fung|vollstreck|mahnung|haftungsbescheid|insolvenz|heute|morgen|dringend|sofort|letzte frist|abgelaufen|verpasst/i;
const MITTEL = /frist|einspruch|bescheid|termin|gr[üu]ndung/i;

export function klassifizieren(frage: string): {
  kategorie: Kategorie;
  dringlichkeit: "hoch" | "mittel" | "niedrig";
  begruendung: string;
} {
  const kategorie = KATEGORIE_REGELN.find((r) => r.muster.test(frage))?.kategorie ?? "Sonstiges";

  if (DRINGEND.test(frage)) {
    return {
      kategorie,
      dringlichkeit: "hoch",
      begruendung: "Die Anfrage enthält Hinweise auf eine laufende Frist oder ein Verfahren. Rückruf am selben Arbeitstag.",
    };
  }
  if (MITTEL.test(frage)) {
    return {
      kategorie,
      dringlichkeit: "mittel",
      begruendung: "Fristbezug erkennbar, aber ohne Anzeichen für unmittelbare Dringlichkeit.",
    };
  }
  return {
    kategorie,
    dringlichkeit: "niedrig",
    begruendung: "Kein Fristbezug erkennbar.",
  };
}

/** Pick the sentences within a chunk that actually overlap the question, so the
 *  user sees the relevant two or three lines rather than a wall of statute. */
function relevanteSaetze(text: string, frageTokens: Set<string>, max = 3): string[] {
  const saetze = text
    .split(/\n+|(?<=\.)\s+(?=[A-ZÄÖÜ(])/)
    .map((s) => s.trim())
    .filter((s) => s.length > 40);

  const bewertet = saetze.map((satz) => {
    const tokens = new Set(tokenisieren(satz));
    let treffer = 0;
    for (const t of frageTokens) if (tokens.has(t)) treffer++;
    return { satz, treffer };
  });

  return bewertet
    .filter((b) => b.treffer > 0)
    .sort((a, b) => b.treffer - a.treffer)
    .slice(0, max)
    .map((b) => b.satz);
}

export function extraktivBeantworten(frage: string): AskResponse {
  const roh = index().suchen(frage, 25);
  const frageTokens = new Set(tokenisieren(frage));
  const { kategorie, dringlichkeit, begruendung } = klassifizieren(frage);

  const top = roh.slice(0, 3).filter((t) => t.score > 1.0);

  const zitate: Zitat[] = top.map((t) => ({
    id: t.chunk.id,
    fundstelle: t.chunk.fundstelle,
    werk: t.chunk.werk,
    tier: t.chunk.tier,
    titel: t.chunk.titel,
    text: t.chunk.text,
    quelle: t.chunk.quelle,
  }));

  const auszuege = top
    .map((t) => {
      const saetze = relevanteSaetze(t.chunk.text, frageTokens);
      if (saetze.length === 0) return null;
      return `${t.chunk.fundstelle} — ${t.chunk.titel} [${t.chunk.id}]\n${saetze.join(" ")}`;
    })
    .filter((s): s is string => s !== null);

  const gefunden = auszuege.length > 0;

  return {
    modus: "extraktiv",
    status: gefunden ? "beantwortet" : "eskalation",
    intake: {
      rohtext: frage,
      kategorie,
      dringlichkeit,
      begruendungDringlichkeit: begruendung,
      entitaeten: [],
      rueckfragen: [],
    },
    antwort: gefunden
      ? `Es wurde keine Antwort formuliert. Folgende Stellen der Wissensbasis sind für diese Anfrage einschlägig und vom Berufsträger zu prüfen:\n\n${auszuege.join("\n\n")}`
      : undefined,
    zitate,
    verworfeneZitate: [],
    eskalationsgrund: gefunden
      ? undefined
      : "In der Wissensbasis wurde keine hinreichend passende Stelle gefunden.",
    diagnostik: {
      kandidaten: roh.length,
      besterScore: Number((roh[0]?.score ?? 0).toFixed(2)),
      schwelle: 1.0,
      ausgewaehlt: top.map((t) => t.chunk.id),
    },
  };
}
