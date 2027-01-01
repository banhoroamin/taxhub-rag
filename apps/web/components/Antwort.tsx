import type { AskResponse, Quelle } from "@/lib/types";

const TIER_STIL: Record<Quelle["tier"], { label: string; klasse: string }> = {
  gesetz: { label: "Gesetz", klasse: "bg-akzent-soft text-akzent border-akzent/30" },
  verwaltungsanweisung: { label: "Verwaltungsanweisung", klasse: "bg-warn-soft text-warn border-warn/30" },
  kanzlei: { label: "Kanzleiwissen", klasse: "bg-paper-line/60 text-ink-soft border-ink-faint/30" },
};

const ZWISCHENTITEL = "text-sm font-semibold uppercase tracking-wide text-ink-faint";

export function TierMarke({ tier }: { tier: Quelle["tier"] }) {
  return (
    <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[11px] ${TIER_STIL[tier].klasse}`}>
      {TIER_STIL[tier].label}
    </span>
  );
}

/** The cited passages, numbered in the order the claims name them. */
export function zitierte(ergebnis: AskResponse): Quelle[] {
  const ids = [...new Set(ergebnis.aussagen.flatMap((a) => a.quellen))];
  return ids
    .map((id) => ergebnis.quellen.find((q) => q.id === id))
    .filter((q): q is Quelle => q !== undefined);
}

/** The answer, one sentence per claim, each with buttons that open what it rests on. */
export function Aussagen({
  ergebnis,
  oeffnen,
}: {
  ergebnis: AskResponse;
  oeffnen: (quelle: Quelle) => void;
}) {
  const quellen = zitierte(ergebnis);
  return (
    <>
      <h2 className={`mb-3 ${ZWISCHENTITEL}`}>Antwort mit Fundstellen</h2>
      <p className="mb-4 rounded-lg border border-warn/30 bg-warn-soft p-3 text-sm text-ink-soft">
        <span className="font-medium text-warn">Noch nicht inhaltlich geprüft.</span> Jede genannte
        Quelle gibt es und lag dem Modell vor. Ob sie die Aussage wirklich trägt, prüft das System
        noch nicht: Bitte Quelle öffnen und vergleichen.
      </p>
      <ul className="space-y-3">
        {ergebnis.aussagen.map((aussage, i) => (
          <li key={i} className="text-[15px] leading-relaxed">
            {aussage.text}{" "}
            {quellen.map(
              (q, nummer) =>
                aussage.quellen.includes(q.id) && (
                  <button
                    key={q.id}
                    onClick={() => oeffnen(q)}
                    aria-label={`Quelle ${nummer + 1} öffnen: ${q.fundstelle}`}
                    className="mr-1 inline-flex min-h-[24px] items-center gap-1 rounded border border-akzent/30 bg-akzent-soft px-1.5 align-baseline text-xs font-medium text-akzent transition hover:border-akzent"
                  >
                    <span className="tabular-nums">{nummer + 1}</span>
                    <span className="font-normal">{q.fundstelle}</span>
                  </button>
                )
            )}
          </li>
        ))}
      </ul>

      <h3 className={`mb-2 mt-5 ${ZWISCHENTITEL}`}>Fundstellen</h3>
      <Quellenliste quellen={quellen} oeffnen={oeffnen} nummeriert />
    </>
  );
}

export function Quellenliste({
  quellen,
  oeffnen,
  nummeriert = false,
}: {
  quellen: Quelle[];
  oeffnen: (quelle: Quelle) => void;
  nummeriert?: boolean;
}) {
  return (
    <ul className="space-y-2">
      {quellen.map((q, i) => (
        <li key={q.id}>
          <button
            onClick={() => oeffnen(q)}
            className="w-full rounded-lg border border-paper-line px-3 py-2 text-left text-sm transition hover:border-akzent"
          >
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              {nummeriert && <span className="w-4 tabular-nums text-ink-faint">{i + 1}</span>}
              <TierMarke tier={q.tier} />
              <span className="font-medium">{q.fundstelle}</span>
              <span className="text-ink-faint">{q.titel}</span>
            </span>
            {q.auszug && (
              <span className="mt-1.5 block text-[13px] leading-relaxed text-ink-soft">{q.auszug}</span>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
