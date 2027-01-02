/** Subject and urgency of a request, by keywords (ADR 0023).
 *
 *  Free and instant, and it misses rare wordings: "zwei Wochen Zeit" is a deadline no word here
 *  knows. So the page says that the sorting is automatic, and nothing depends on it. A small model
 *  for this is part of the last step of Phase 3. */

import type { Einordnung, Kategorie } from "./types";

const KATEGORIE_REGELN: { kategorie: Kategorie; muster: RegExp }[] = [
  { kategorie: "Umsatzsteuer", muster: /umsatzsteuer|vorsteuer|kleinunternehm|rechnung|reverse charge|\bust\b|mehrwertsteuer/i },
  { kategorie: "Aufbewahrung & GoBD", muster: /aufbewahr|archiv|gobd|beleg|unterlagen vernicht|digitalisier/i },
  { kategorie: "Fristen & Verfahren", muster: /frist|abgabe|versp[äa]t|erkl[äa]rung|finanzamt|bescheid|einspruch|pr[üu]fung|zuschlag/i },
  { kategorie: "Gewinnermittlung & Abschreibung", muster: /abschreib|gewinn|investition|anschaffung|wirtschaftsgut|betriebsausgab/i },
  { kategorie: "Kanzleiorganisation", muster: /honorar|kosten|geb[üu]hr|mandat|vollmacht|termin|onboarding|wechsel/i },
];

const DRINGEND = /pr[üu]fungsanordnung|betriebspr[üu]fung|vollstreck|mahnung|haftungsbescheid|insolvenz|heute|morgen|dringend|sofort|letzte frist|abgelaufen|verpasst/i;
const MITTEL = /frist|einspruch|bescheid|termin|gr[üu]ndung/i;

export function einordnen(frage: string): Einordnung {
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
