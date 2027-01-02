"use client";

import { useEffect, useRef, useState } from "react";
import type { Dokument, Quelle } from "@/lib/types";
import { TierMarke } from "./Antwort";

/** The cited section, highlighted, where it stands in its document: whether an Absatz supports a
 *  sentence often depends on its neighbours. The cited text is there at once, because it came with
 *  the answer; the rest of the document is fetched when the panel opens.
 *
 *  A native modal <dialog>: the browser keeps the focus inside, closes it on Escape and gives the
 *  focus back to the button that opened it. */
export function Quellenfenster({ quelle, schliessen }: { quelle: Quelle; schliessen: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const zitiert = useRef<HTMLElement>(null);
  const [dokument, setDokument] = useState<Dokument | null>(null);
  const [fehlt, setFehlt] = useState(false);

  useEffect(() => {
    // Development mounts twice. Closing in a cleanup would fire onClose and shut the panel at once.
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  useEffect(() => {
    const abbruch = new AbortController();
    fetch(`/api/dokument/${encodeURIComponent(quelle.dokumentId)}`, {
      signal: AbortSignal.any([abbruch.signal, AbortSignal.timeout(15_000)]),
    })
      .then(async (r) => {
        if (!r.ok) throw new Error();
        const geladen = (await r.json()) as Dokument;
        if (!geladen.abschnitte.some((a) => a.id === quelle.id)) throw new Error();
        setDokument(geladen);
      })
      .catch(() => {
        if (!abbruch.signal.aborted) setFehlt(true);
      });
    return () => abbruch.abort();
  }, [quelle]);

  useEffect(() => {
    zitiert.current?.scrollIntoView({ block: "start" });
  }, [dokument]);

  const abschnitte = dokument?.abschnitte ?? [quelle];

  return (
    <dialog
      ref={dialog}
      onClose={schliessen}
      onClick={(e) => {
        // Only the backdrop is the dialog itself; everything inside it is a child.
        if (e.target === dialog.current) dialog.current.close();
      }}
      aria-labelledby="quelle-titel"
      className="quellenfenster m-0 ml-auto h-dvh max-h-none w-full max-w-xl bg-paper-card text-ink shadow-premium-lg"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-start gap-3 border-b border-paper-line p-5">
          <div className="min-w-0 flex-1">
            <TierMarke tier={quelle.tier} />
            <h2 id="quelle-titel" className="mt-2 text-lg font-semibold leading-snug">
              {quelle.fundstelle}
            </h2>
            <p className="text-sm text-ink-soft">{quelle.titel}</p>
            <p className="mt-1 text-xs text-ink-faint">
              {quelle.werk}
              {dokument?.stand && ` · Stand: ${dokument.stand}`}
            </p>
            {quelle.url && (
              <a
                href={quelle.url}
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-block text-sm text-akzent underline"
              >
                Im Original öffnen
              </a>
            )}
          </div>
          <button
            onClick={() => dialog.current?.close()}
            className="min-h-[44px] rounded-lg border border-paper-line px-3 text-sm transition hover:border-akzent"
          >
            Schließen
          </button>
        </header>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {fehlt && (
            <p className="text-sm text-ink-soft">
              Der übrige Text ist gerade nicht verfügbar. Gezeigt wird nur die zitierte Stelle.
            </p>
          )}
          {abschnitte.map((a) => {
            const istZitiert = a.id === quelle.id;
            return (
              <section
                key={a.id}
                ref={istZitiert ? zitiert : undefined}
                aria-label={istZitiert ? `Zitierte Stelle: ${a.fundstelle}` : a.fundstelle}
                className={
                  istZitiert
                    ? "scroll-mt-5 rounded-r-lg border-l-4 border-marker-rand bg-marker p-4"
                    : "border-l-4 border-transparent px-4"
                }
              >
                <p className={`mb-1 text-xs ${istZitiert ? "font-semibold text-ink" : "text-ink-faint"}`}>
                  {a.fundstelle}
                  {istZitiert && " · zitierte Stelle"}
                </p>
                <p className="whitespace-pre-wrap text-[14px] leading-relaxed">{a.text}</p>
              </section>
            );
          })}
        </div>
      </div>
    </dialog>
  );
}
