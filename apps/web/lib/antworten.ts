/** What the page gets for a question: the service's answer, or without it the passages the app finds
 *  by itself. Never an error page, and never an answer nobody checked the sources of. */

import { chunks } from "./corpus";
import {
  antwortHolen,
  DienstFehler,
  dokumentHolen,
  einstellungen,
  type DienstAntwort,
  type Grund,
} from "./dienst";
import { einordnen } from "./einordnung";
import { auszug, fundstellen, sichtbar } from "./extraktiv";
import type { AskResponse, Dokument } from "./types";

type Env = Record<string, string | undefined>;

const HINWEIS: Record<Grund, string> = {
  aus: "Der Antwortdienst ist nicht erreichbar.",
  langsam: "Der Antwortdienst hat nicht rechtzeitig geantwortet.",
  schluessel: "Der Antwortdienst hat den Kanzlei-Schlüssel abgelehnt (TAXHUB_STAFF_KEY).",
  form: "Der Antwortdienst hat unerwartet geantwortet.",
  einstellung: "Die Adresse des Antwortdienstes ist ungültig (TAXHUB_SERVICE_URL).",
};

const NICHT_GEDECKT =
  "Die gefundenen Stellen der Wissensbasis beantworten diese Frage nicht. Ein Berufsträger übernimmt.";
const NICHTS_GEFUNDEN = "In der Wissensbasis wurde keine passende Stelle gefunden.";

export async function beantworten(frage: string, env: Env): Promise<AskResponse> {
  try {
    return ausDienst(frage, await antwortHolen(frage, einstellungen(env)), env);
  } catch (fehler) {
    return ausApp(frage, ursache(fehler), env);
  }
}

/** A whole document for the source panel; null if there is none this caller may see. */
export async function dokument(id: string, env: Env): Promise<Dokument | null> {
  try {
    return await dokumentHolen(id, einstellungen(env));
  } catch (fehler) {
    const intern = darfInternes(env, ursache(fehler));
    const abschnitte = chunks().filter((c) => c.dokumentId === id && sichtbar(c, intern));
    const [erster] = abschnitte;
    if (!erster) return null;
    return {
      id,
      werk: erster.werk,
      titel: erster.titel,
      tier: erster.tier,
      stand: erster.stand,
      abschnitte: abschnitte.map((c) => ({ id: c.id, fundstelle: c.fundstelle, text: c.text })),
    };
  }
}

/** Internal passages without the service: only if the app has a key, and it was not refused. */
export function darfInternes(env: Env, grund?: Grund): boolean {
  return Boolean(env.TAXHUB_STAFF_KEY) && grund !== "schluessel";
}

function ursache(fehler: unknown): Grund {
  if (!(fehler instanceof DienstFehler)) throw fehler;
  // The reason alone: a question never goes into a log.
  console.warn(`[TaxHub] ${fehler.message}. Die App sucht im eigenen Korpus.`);
  return fehler.grund;
}

export function ausDienst(frage: string, a: DienstAntwort, env: Env): AskResponse {
  const geschrieben = a.status !== "passages";
  // The service has removed every source it did not hand out. Checked again here, because a claim
  // whose source cannot be opened must not reach the page, whoever wrote the service.
  const vorhanden = new Set(a.passages.map((p) => p.id));
  const aussagen = a.claims
    .map((c) => ({ text: c.text, quellen: c.sources.filter((id) => vorhanden.has(id)) }))
    .filter((c) => c.quellen.length > 0);
  const fremd = a.claims.flatMap((c) => c.sources).filter((id) => !vorhanden.has(id));
  const beantwortet = a.status === "answered" && aussagen.length > 0;
  const gefunden = a.passages.length > 0;
  const status = beantwortet ? "beantwortet" : geschrieben || !gefunden ? "eskalation" : "fundstellen";
  const millisekunden = Object.values(a.milliseconds).reduce((summe, ms) => summe + ms, 0);

  return {
    status,
    frage,
    einordnung: einordnen(frage),
    aussagen: beantwortet ? aussagen : [],
    quellen: a.passages.map((p) => ({
      id: p.id,
      dokumentId: p.document,
      fundstelle: p.citation,
      werk: p.work,
      tier: p.tier,
      titel: p.title,
      text: p.text,
      url: p.url,
      auszug: geschrieben ? undefined : auszug(p.text, frage),
    })),
    verworfeneZitate: [...new Set([...a.invented, ...fremd])],
    entfernteAussagen: a.removed + a.claims.length - aussagen.length,
    eskalationsgrund: status !== "eskalation" ? undefined : gefunden ? NICHT_GEDECKT : NICHTS_GEFUNDEN,
    hinweis: geschrieben ? undefined : "Das Sprachmodell ist nicht bereit. Nach dem Start braucht es bis zu zwei Minuten.",
    entwurfMoeglich: Boolean(env.ANTHROPIC_API_KEY),
    diagnostik: {
      herkunft: "dienst",
      profil: a.profile,
      suchmodus: a.mode,
      modell: a.model,
      ungelesen: a.left_out,
      sekunden: millisekunden / 1000,
    },
  };
}

function ausApp(frage: string, grund: Grund, env: Env): AskResponse {
  const intern = darfInternes(env, grund);
  const quellen = fundstellen(frage, intern);
  return {
    status: quellen.length > 0 ? "fundstellen" : "eskalation",
    frage,
    einordnung: einordnen(frage),
    aussagen: [],
    quellen,
    verworfeneZitate: [],
    entfernteAussagen: 0,
    eskalationsgrund: quellen.length > 0 ? undefined : NICHTS_GEFUNDEN,
    hinweis: HINWEIS[grund],
    entwurfMoeglich: false,
    diagnostik: {
      herkunft: "app",
      profil: intern ? "staff" : "client",
      suchmodus: "bm25",
      modell: null,
      ungelesen: [],
      sekunden: null,
    },
  };
}
