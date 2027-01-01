/** The client of the RAG service (services/rag/rag/api/app.py), for the server side only: the staff
 *  key must never reach the browser.
 *
 *  Whatever goes wrong becomes a DienstFehler with a reason, and the caller falls back to the app's
 *  own corpus. The form of every answer is checked, because a page that trusts it would break on
 *  the first surprise. scripts/test-dienst.ts reads the same examples as the service's own tests. */

import type { Dokument, Suchmodus, Tier } from "./types";

export type Grund = "aus" | "langsam" | "schluessel" | "form" | "einstellung";

export class DienstFehler extends Error {
  constructor(readonly grund: Grund) {
    super(`RAG-Dienst: ${grund}`);
  }
}

export interface Einstellungen {
  url: string;
  schluessel: string | null;
  /** Milliseconds. Less than the browser waits (55 s), so that the fallback still arrives. */
  wartezeit: number;
}

export interface DienstPassage {
  id: string;
  document: string;
  citation: string;
  work: string;
  title: string;
  tier: Tier;
  url: string | null;
  text: string;
}

export interface DienstAntwort {
  profile: "staff" | "client";
  mode: Suchmodus;
  status: "answered" | "refused" | "passages";
  claims: { text: string; sources: string[] }[];
  invented: string[];
  removed: number;
  left_out: string[];
  model: string | null;
  passages: DienstPassage[];
  milliseconds: Record<string, number>;
}

const DIESER_RECHNER = ["127.0.0.1", "localhost", "[::1]"];

export function einstellungen(env: Record<string, string | undefined>): Einstellungen {
  const url = env.TAXHUB_SERVICE_URL || "http://127.0.0.1:8000";
  let adresse: URL;
  try {
    adresse = new URL(url);
  } catch {
    throw new DienstFehler("einstellung");
  }
  // Questions are client data: they do not cross a network unencrypted (ADR 0012).
  const geschuetzt =
    adresse.protocol === "https:" ||
    (adresse.protocol === "http:" && DIESER_RECHNER.includes(adresse.hostname));
  if (!geschuetzt) throw new DienstFehler("einstellung");
  return { url: url.replace(/\/+$/, ""), schluessel: env.TAXHUB_STAFF_KEY || null, wartezeit: 50_000 };
}

export async function antwortHolen(frage: string, e: Einstellungen): Promise<DienstAntwort> {
  const daten = await abrufen(e, "/answer", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: frage }),
  });
  if (!istAntwort(daten)) throw new DienstFehler("form");
  return daten;
}

/** null: the service knows no such document, or not for this caller. */
export async function dokumentHolen(id: string, e: Einstellungen): Promise<Dokument | null> {
  const daten = await abrufen(e, `/documents/${encodeURIComponent(id)}`, {});
  if (daten === null) return null;
  if (!istObjekt(daten) || !istListe(daten.sections, istAbschnitt) || !texte(daten, "id", "work", "title", "tier")) {
    throw new DienstFehler("form");
  }
  return {
    id: daten.id as string,
    werk: daten.work as string,
    titel: daten.title as string,
    tier: daten.tier as Tier,
    stand: typeof daten.version === "string" ? daten.version : null,
    abschnitte: daten.sections.map((a) => ({ id: a.id, fundstelle: a.citation, text: a.text })),
  };
}

/** The JSON of an answer, null for 404. */
async function abrufen(e: Einstellungen, pfad: string, anfrage: RequestInit): Promise<unknown> {
  const kopf = new Headers(anfrage.headers);
  if (e.schluessel) kopf.set("Authorization", `Bearer ${e.schluessel}`);
  let status: number;
  let roh: string;
  try {
    const r = await fetch(e.url + pfad, {
      ...anfrage,
      headers: kopf,
      cache: "no-store",
      redirect: "error", // the key goes to the address in the settings and nowhere else
      signal: AbortSignal.timeout(e.wartezeit),
    });
    status = r.status;
    roh = await r.text();
  } catch (fehler) {
    throw new DienstFehler((fehler as Error).name === "TimeoutError" ? "langsam" : "aus");
  }
  if (status === 404) return null;
  if (status === 401) throw new DienstFehler("schluessel");
  if (status >= 500) throw new DienstFehler("aus");
  if (status !== 200) throw new DienstFehler("form");
  try {
    return JSON.parse(roh);
  } catch {
    throw new DienstFehler("form");
  }
}

type Objekt = Record<string, unknown>;

const istObjekt = (x: unknown): x is Objekt => typeof x === "object" && x !== null && !Array.isArray(x);
const istText = (x: unknown): x is string => typeof x === "string";
const texte = (x: Objekt, ...felder: string[]) => felder.every((f) => istText(x[f]));

function istListe<T>(x: unknown, pruefen: (y: unknown) => y is T): x is T[] {
  return Array.isArray(x) && x.every(pruefen);
}

const istAbschnitt = (x: unknown): x is { id: string; citation: string; text: string } =>
  istObjekt(x) && texte(x, "id", "citation", "text");

const istAussage = (x: unknown): x is DienstAntwort["claims"][number] =>
  istObjekt(x) && istText(x.text) && istListe(x.sources, istText);

const istPassage = (x: unknown): x is DienstPassage =>
  istObjekt(x) &&
  texte(x, "id", "document", "citation", "work", "title", "text") &&
  ["gesetz", "verwaltungsanweisung", "kanzlei"].includes(x.tier as string) &&
  (x.url === null || istText(x.url));

const istAntwort = (x: unknown): x is DienstAntwort =>
  istObjekt(x) &&
  ["staff", "client"].includes(x.profile as string) &&
  ["full", "hybrid", "bm25"].includes(x.mode as string) &&
  ["answered", "refused", "passages"].includes(x.status as string) &&
  istListe(x.claims, istAussage) &&
  istListe(x.passages, istPassage) &&
  istListe(x.invented, istText) &&
  istListe(x.left_out, istText) &&
  typeof x.removed === "number" &&
  (x.model === null || istText(x.model)) &&
  istObjekt(x.milliseconds);
