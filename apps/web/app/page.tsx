"use client";

import { useEffect, useState } from "react";
import { Aussagen, Quellenliste, zitierte } from "@/components/Antwort";
import { Quellenfenster } from "@/components/Quellenfenster";
import type { AskResponse, DraftResponse, Quelle } from "@/lib/types";

// Mirrors the real pipeline stages rather than a generic spinner, so a wait of ten seconds and
// more reads as progress instead of a stall. The last stage is the long one, so it stays.
const ASK_PHASEN = [
  "Wissensbasis wird durchsucht …",
  "Passende Quellen werden bewertet …",
  "Antwort wird formuliert und mit Belegen abgeglichen …",
];
const DRAFT_PHASEN = [
  "Fallspezifische Anforderungen werden geprüft …",
  "E-Mail-Entwurf wird verfasst …",
  "Checkliste wird zusammengestellt …",
];

function Ladephase({ phasen }: { phasen: string[] }) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    setIndex(0);
    const uhr = setInterval(() => setIndex((i) => Math.min(i + 1, phasen.length - 1)), 1800);
    return () => clearInterval(uhr);
  }, [phasen]);

  return (
    <div className="anim-auf flex items-center gap-3 rounded-2xl border border-paper-line bg-paper-card p-4 shadow-premium">
      <span className="lade-punkte flex gap-1" aria-hidden>
        <span></span>
        <span></span>
        <span></span>
      </span>
      <p key={index} className="anim-auf text-sm text-ink-soft">
        {phasen[index]}
      </p>
    </div>
  );
}

const BEISPIELE = [
  {
    label: "Kleinunternehmer",
    text: "Ich habe letztes Jahr 20.000 Euro Umsatz gemacht und rechne dieses Jahr mit 40.000 Euro. Muss ich jetzt Umsatzsteuer ausweisen?",
  },
  {
    label: "Falsche Annahme",
    text: "Stimmt es, dass die Kleinunternehmergrenze weiterhin bei 22.000 Euro liegt?",
  },
  {
    label: "Aufbewahrung",
    text: "Wie lange muss ich meine Buchungsbelege aufbewahren und darf ich sie digital archivieren?",
  },
  {
    label: "Frist",
    text: "Wann muss meine Steuererklärung beim Finanzamt sein, wenn Sie mich beraten?",
  },
  {
    label: "Ausserhalb der Wissensbasis",
    text: "Wie lange ist die Kündigungsfrist in meinem Arbeitsvertrag?",
  },
];

function MarkeIcon({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden>
      <path
        d="M6 3.5h9L19.5 8v12a1 1 0 0 1-1 1h-12.5a1 1 0 0 1-1-1v-15.5a1 1 0 0 1 1-1Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M14.5 3.5V8h5" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M8.5 13.5 10.5 15.5 15 11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function Seite() {
  const [frage, setFrage] = useState("");
  const [laedt, setLaedt] = useState(false);
  const [ergebnis, setErgebnis] = useState<AskResponse | null>(null);
  const [fehler, setFehler] = useState<string | null>(null);
  const [offen, setOffen] = useState<Quelle | null>(null);
  const [entwurf, setEntwurf] = useState<DraftResponse | null>(null);
  const [entwurfLaedt, setEntwurfLaedt] = useState(false);
  const [entwurfFehler, setEntwurfFehler] = useState<string | null>(null);
  const [kopiert, setKopiert] = useState(false);

  async function entwerfen(e: AskResponse) {
    setEntwurfLaedt(true);
    setEntwurfFehler(null);
    setEntwurf(null);
    const abbruch = new AbortController();
    const uhr = setTimeout(() => abbruch.abort(), 55_000);
    try {
      const r = await fetch("/api/draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          frage: e.frage,
          quellenIds: zitierte(e).map((q) => q.id),
        }),
        signal: abbruch.signal,
      });
      const roh = await r.text();
      const daten = roh ? JSON.parse(roh) : null;
      if (!r.ok) throw new Error(daten?.fehler ?? `Fehler (HTTP ${r.status}).`);
      setEntwurf(daten as DraftResponse);
    } catch (err) {
      setEntwurfFehler(
        err instanceof DOMException && err.name === "AbortError"
          ? "Zeitüberschreitung beim Entwurf."
          : err instanceof Error
            ? err.message
            : "Unbekannter Fehler."
      );
    } finally {
      clearTimeout(uhr);
      setEntwurfLaedt(false);
    }
  }

  async function senden(text: string) {
    if (text.trim().length < 5) return;
    setLaedt(true);
    setFehler(null);
    setErgebnis(null);
    setOffen(null);
    setEntwurf(null);
    setEntwurfFehler(null);
    // Client-side ceiling as well, so the spinner can never hang forever even if
    // the server stops responding entirely.
    const abbruch = new AbortController();
    const uhr = setTimeout(() => abbruch.abort(), 55_000);
    try {
      const r = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ frage: text }),
        signal: abbruch.signal,
      });
      // Read as text first: an upstream crash can return an empty body, and
      // res.json() would then mask the real status behind a parse error.
      const roh = await r.text();
      let daten: unknown = null;
      try {
        daten = roh ? JSON.parse(roh) : null;
      } catch {
        throw new Error(`Serverantwort war kein JSON (HTTP ${r.status}). ${roh.slice(0, 200)}`);
      }
      if (!r.ok) {
        const msg = (daten as { fehler?: string } | null)?.fehler;
        throw new Error(msg ?? `Die Anfrage konnte nicht bearbeitet werden (HTTP ${r.status}).`);
      }
      setErgebnis(daten as AskResponse);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        setFehler("Zeitüberschreitung — der Server hat nicht innerhalb von 55 Sekunden geantwortet.");
      } else {
        setFehler(e instanceof Error ? e.message : "Unbekannter Fehler.");
      }
    } finally {
      clearTimeout(uhr);
      setLaedt(false);
    }
  }

  return (
    <>
      <header className="taxhub-hero border-b border-black/40">
        <div className="mx-auto max-w-3xl px-5 py-9 md:py-12">
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-akzent-bright/15 text-akzent-bright ring-1 ring-inset ring-akzent-bright/30">
              <MarkeIcon className="h-5 w-5" />
            </span>
            <h1 className="text-xl font-semibold tracking-tight text-white">TaxHub</h1>
            <span className="text-sm text-white/50">Anfrage-Assistent für Steuerkanzleien</span>
            <span className="rounded-full border border-white/15 bg-white/[0.06] px-2.5 py-0.5 text-xs font-medium text-white/70 sm:ml-auto">
              Interne Anwendung — ausschliesslich für Kanzleimitarbeitende
            </span>
          </div>
          <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-white/55">
            Kein mandantenseitiger Chatbot: Kanzleimitarbeitende erfassen hier das Anliegen, das ein
            Mandant geschildert hat. Das Ergebnis ist ein <strong className="font-semibold text-white/85">Entwurf</strong>, den
            ein Berufsträger prüft, bevor er den Mandanten erreicht. Jede Antwort stammt ausschliesslich
            aus der hinterlegten Wissensbasis und ist mit der Fundstelle belegt. Ist eine Frage nicht
            gedeckt, wird sie nicht beantwortet, sondern an den Berufsträger eskaliert.
          </p>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-5 py-10 md:py-14">
        <section aria-label="Anfrage" className="rounded-2xl border border-paper-line bg-paper-card p-5 shadow-premium">
        <label htmlFor="frage" className="block text-sm font-medium">
          Anliegen des Mandanten
        </label>
        <textarea
          id="frage"
          value={frage}
          onChange={(e) => setFrage(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) senden(frage);
          }}
          rows={4}
          placeholder="Beschreiben Sie die Anfrage so, wie sie am Telefon geschildert wurde …"
          className="mt-2 w-full resize-y rounded-lg border border-paper-line bg-white p-3 text-[15px] leading-relaxed placeholder:text-ink-faint transition focus:border-akzent focus:outline-none focus:ring-2 focus:ring-akzent/15"
        />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            onClick={() => senden(frage)}
            disabled={laedt || frage.trim().length < 5}
            className="flex min-h-[44px] items-center gap-2 rounded-lg bg-akzent px-5 text-sm font-medium text-white shadow-sm shadow-akzent/25 transition hover:bg-akzent/90 hover:shadow-md hover:shadow-akzent/25 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
          >
            {laedt && <span className="lade-ring" aria-hidden />}
            {laedt ? "Wird bearbeitet …" : "Anfrage prüfen"}
          </button>
          <span className="text-xs text-ink-faint">⌘/Strg + Enter</span>
        </div>

        <div className="mt-4 border-t border-paper-line pt-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-faint">
            Beispielanfragen
          </p>
          <div className="flex flex-wrap gap-2">
            {BEISPIELE.map((b) => (
              <button
                key={b.label}
                onClick={() => {
                  setFrage(b.text);
                  senden(b.text);
                }}
                disabled={laedt}
                className="min-h-[36px] rounded-full border border-paper-line bg-white px-3 text-xs text-ink-soft transition hover:border-akzent hover:bg-akzent-soft hover:text-akzent disabled:opacity-40"
              >
                {b.label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <div aria-live="polite" className="mt-6">
        {laedt && !ergebnis && <Ladephase phasen={ASK_PHASEN} />}

        {fehler && (
          <div className="anim-auf rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
            {fehler}
          </div>
        )}

        {ergebnis && (
          <div className="anim-auf space-y-4">
            {ergebnis.hinweis && (
              <div className="rounded-2xl border border-warn/30 bg-warn-soft p-4 text-sm text-ink">
                <p className="font-medium text-warn">Eingeschränkter Modus: nur Quellensuche</p>
                <p className="mt-1 text-ink-soft">
                  {ergebnis.hinweis} Es wird keine Antwort formuliert, nur Stellen der Wissensbasis
                  werden angezeigt.
                </p>
              </div>
            )}
            <EinordnungKarte ergebnis={ergebnis} />

            {ergebnis.status === "beantwortet" && (
              <section className="rounded-2xl border border-paper-line bg-paper-card p-5 shadow-premium">
                <Aussagen ergebnis={ergebnis} oeffnen={setOffen} />
                <div className="mt-5 border-t border-paper-line pt-4">
                  <button
                    onClick={() => entwerfen(ergebnis)}
                    disabled={entwurfLaedt || !ergebnis.entwurfMoeglich}
                    className="flex min-h-[44px] items-center gap-2 rounded-lg border border-akzent px-4 text-sm font-medium text-akzent transition hover:bg-akzent-soft disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {entwurfLaedt && (
                      <span
                        className="lade-ring"
                        style={{ borderColor: "rgba(27,77,62,0.25)", borderTopColor: "#1b4d3e" }}
                        aria-hidden
                      />
                    )}
                    {entwurfLaedt ? "Entwurf wird erstellt …" : "Mandanten-E-Mail und Checkliste entwerfen"}
                  </button>
                  <p className="mt-2 text-xs text-ink-soft">
                    {ergebnis.entwurfMoeglich
                      ? "Achtung: Dafür gehen die Anfrage und die Fundstellen an einen externen Anbieter (Anthropic). Es entsteht ein Entwurf zur Prüfung durch den Berufsträger; versendet wird nichts."
                      : "Nicht verfügbar: Der Entwurf braucht einen externen Modellzugang (ANTHROPIC_API_KEY)."}
                  </p>
                  {entwurfLaedt && (
                    <div className="mt-3">
                      <Ladephase phasen={DRAFT_PHASEN} />
                    </div>
                  )}
                </div>
              </section>
            )}

            {ergebnis.status === "fundstellen" && (
              <section className="rounded-2xl border border-paper-line bg-paper-card p-5 shadow-premium">
                <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-ink-faint">
                  Gefundene Stellen
                </h2>
                <p className="mb-3 text-sm text-ink-soft">
                  Ob sie die Frage beantworten, hat niemand geprüft. Ein Berufsträger entscheidet.
                </p>
                <Quellenliste quellen={ergebnis.quellen} oeffnen={setOffen} />
              </section>
            )}

            {ergebnis.status === "eskalation" && (
              <section className="rounded-2xl border border-warn/30 bg-warn-soft p-5">
                <h2 className="text-sm font-semibold uppercase tracking-wide text-warn">
                  Keine Antwort — Eskalation an den Berufsträger
                </h2>
                <p className="mt-2 text-[15px] leading-relaxed text-ink">{ergebnis.eskalationsgrund}</p>
                <p className="mt-3 text-sm text-ink-soft">
                  Es wurde bewusst keine inhaltliche Auskunft erzeugt.
                </p>
              </section>
            )}

            {entwurfFehler && (
              <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
                {entwurfFehler}
              </div>
            )}

            {entwurf && (
              <section className="anim-auf rounded-2xl border border-akzent/30 bg-paper-card p-5 shadow-premium">
                <div className="mb-3 flex items-center justify-between gap-3">
                  <h2 className="text-sm font-semibold uppercase tracking-wide text-ink-faint">
                    Entwurf — zur Prüfung durch den Berufsträger
                  </h2>
                  <button
                    onClick={() => {
                      navigator.clipboard.writeText(`Betreff: ${entwurf.betreff}\n\n${entwurf.email}`);
                      setKopiert(true);
                      setTimeout(() => setKopiert(false), 2000);
                    }}
                    className="min-h-[36px] rounded-lg border border-paper-line px-3 text-xs transition hover:border-akzent"
                  >
                    {kopiert ? "Kopiert" : "E-Mail kopieren"}
                  </button>
                </div>

                <p className="text-sm font-medium">Betreff: {entwurf.betreff}</p>
                <p className="mt-2 whitespace-pre-wrap text-[15px] leading-relaxed">{entwurf.email}</p>

                {entwurf.checkliste.length > 0 && (
                  <>
                    <h3 className="mb-2 mt-5 text-sm font-semibold uppercase tracking-wide text-ink-faint">
                      Benötigte Unterlagen
                    </h3>
                    <ul className="space-y-1.5">
                      {entwurf.checkliste.map((p, i) => (
                        <li key={i} className="flex gap-2 text-sm">
                          <span aria-hidden className="mt-0.5 text-akzent">☐</span>
                          <span>
                            <span className="font-medium">{p.posten}</span>
                            <span className="text-ink-soft"> — {p.warum}</span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}

                {entwurf.rueckfragen.length > 0 && (
                  <>
                    <h3 className="mb-1 mt-5 text-sm font-semibold uppercase tracking-wide text-ink-faint">
                      Offene Punkte
                    </h3>
                    <ul className="list-disc pl-5 text-sm text-ink-soft">
                      {entwurf.rueckfragen.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </>
                )}

                {entwurf.verworfeneZitate.length > 0 && (
                  <p className="mt-4 rounded-lg bg-red-50 p-2 text-xs text-red-700">
                    Verworfene Zitate (nicht in den Quellen der Anfrage):{" "}
                    {entwurf.verworfeneZitate.join(", ")}
                  </p>
                )}
              </section>
            )}

            <Diagnostik ergebnis={ergebnis} />
          </div>
        )}
      </div>

      {offen && <Quellenfenster key={offen.id} quelle={offen} schliessen={() => setOffen(null)} />}

      <footer className="mt-12 border-t border-paper-line pt-5 text-xs text-ink-faint">
        Wissensbasis: reale Gesetzestexte (dejure.org, gemeinfrei nach § 5 UrhG) und Kanzleiwissen
        (synthetisch, als solches gekennzeichnet).
      </footer>
      </main>
    </>
  );
}

function EinordnungKarte({ ergebnis }: { ergebnis: AskResponse }) {
  const { kategorie, dringlichkeit, begruendung } = ergebnis.einordnung;
  const farbe =
    dringlichkeit === "hoch"
      ? "bg-red-50 text-red-800 border-red-200"
      : dringlichkeit === "mittel"
        ? "bg-warn-soft text-warn border-warn/30"
        : "bg-akzent-soft text-akzent border-akzent/30";

  return (
    <section className="rounded-2xl border border-paper-line bg-paper-card p-5 shadow-premium">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-ink-faint">
        Erfasste Anfrage
      </h2>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-full border border-paper-line px-2.5 py-1">{kategorie}</span>
        <span className={`rounded-full border px-2.5 py-1 ${farbe}`}>Dringlichkeit: {dringlichkeit}</span>
      </div>
      <p className="mt-2 text-sm text-ink-soft">{begruendung}</p>
      <p className="mt-1 text-xs text-ink-soft">
        Automatisch nach Stichwörtern eingeordnet. Bitte prüfen, vor allem die Dringlichkeit.
      </p>
    </section>
  );
}

const SUCHE: Record<AskResponse["diagnostik"]["suchmodus"], string> = {
  full: "Wörter und Bedeutung, danach neu sortiert",
  hybrid: "Wörter und Bedeutung, ohne Nachsortierung (eingeschränkt)",
  bm25: "nur Wörter (eingeschränkt)",
};

function Diagnostik({ ergebnis }: { ergebnis: AskResponse }) {
  const { herkunft, profil, suchmodus, modell, ungelesen, sekunden } = ergebnis.diagnostik;
  const verworfen = ergebnis.verworfeneZitate;
  const fundstelle = (id: string) => ergebnis.quellen.find((q) => q.id === id)?.fundstelle ?? id;
  return (
    <>
      {profil === "client" && (
        <p className="text-sm text-ink-soft">
          Ohne gültigen Kanzlei-Schlüssel (TAXHUB_STAFF_KEY): Internes Kanzleiwissen bleibt ausgeblendet.
        </p>
      )}
      {verworfen.length > 0 && (
        <p className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          Verworfene Quellenangaben, die dem Modell nicht vorlagen: {verworfen.join(", ")}.
          {ergebnis.entfernteAussagen > 0 &&
            ` Ohne gültige Quelle entfernt: ${ergebnis.entfernteAussagen} ${
              ergebnis.entfernteAussagen === 1 ? "Aussage" : "Aussagen"
            }.`}
        </p>
      )}
      <details className="rounded-2xl border border-paper-line bg-paper-card p-4 text-sm">
        <summary className="cursor-pointer font-medium">Nachvollziehbarkeit</summary>
        <div className="mt-3 space-y-1 text-ink-soft">
          <p>Suche: {SUCHE[suchmodus]}{herkunft === "app" && ", in der App selbst"}</p>
          <p>Gefunden: {ergebnis.quellen.map((q) => q.fundstelle).join(", ") || "nichts"}</p>
          {ungelesen.length > 0 && (
            <p>Vom Modell nicht gelesen, weil zu lang: {ungelesen.map(fundstelle).join(", ")}</p>
          )}
          <p>Antwort geschrieben von: {modell ?? "niemandem"}</p>
          {sekunden !== null && <p>Dauer: {sekunden.toFixed(1).replace(".", ",")} Sekunden</p>}
        </div>
      </details>
    </>
  );
}
