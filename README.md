# TaxHub — grounded intake assistant for German tax firms

**Case-study demo (frozen):** <https://taxhub-mvp-sigma.vercel.app> · original repo:
[banhoroamin/taxhub-mvp](https://github.com/banhoroamin/taxhub-mvp)

> **Status.** This began as a 2-hour company-building case study (frozen at tag `case-study-v1`).
> It is now being developed into a production-grade RAG system — hybrid retrieval, grounded
> generation, evaluation and LLMOps. Plan: [`docs/ROADMAP.md`](docs/ROADMAP.md). The business
> sections below are from the original case study.

An AI front desk for Steuerkanzleien. It captures an inbound Mandantenanfrage, classifies and
prioritises it, answers **only** from a corpus of real German statute and the firm's own internal
rules — with resolvable citations — and **refuses and escalates** when the question is not covered.

**This is an internal tool for Kanzlei staff, not a client-facing chatbot.** A firm employee enters
what a Mandant said; the output is a *draft* that a Berufsträger reviews before anything reaches the
Mandant. That distinction is legally load-bearing — see [Berufsrecht](#berufsrecht-why-this-is-staff-facing-by-design).

---

## Why the demo is the knowledge layer when the memo argues for intake

The memo's claim is that the *business* is won at the front desk. The *demonstrable* slice in two
hours is the grounded knowledge core — telephony needs a phone number, a carrier, and a week. I built
the part that can be honestly proven rather than the part that demos better as a mock.

What the MVP does show is the **intake object itself**: the structured Anfrage, the classification,
the urgency, the escalation record — the data structure DATEV does not have. That object is the
wedge; the voice channel in front of it is engineering, not risk.

Provable over impressive.

---

## Why intake, not knowledge

The obvious wedge for a vertical AI hub in German tax is the knowledge layer. That window is
closing: [Taxy.io](https://www.taxy.io/) reached 1,500+ tax firms, had its AI pass all three written
Steuerberaterprüfung exams, and was
[acquired by Visma in August 2025](https://www.aachen.digital/news/erfolgsstory-aachener-startup-taxy-io-gehoert-jetzt-zu-visma/).
Research assistance is being absorbed into incumbent suites.

The unautomated pain is the front desk:

- **83%** of firms name recruiting as their biggest challenge
- **59.1%** of open positions at Einzelpraxen go unfilled
- telephone load is widely cited at ~47% of staff time, but the only traceable source is a vendor
  selling into this market — treated as directional, and it is the first thing the 30-day plan tests
- DATEV (60–80% share) starts at the *Beleg* — it has **no intake object at all**

That is an existing budget that cannot be spent, because the person cannot be hired.
[jupus](https://www.jupus.de/preise) proved the mechanic in the adjacent legal vertical at
€97/user + €97 platform base, 2,000+ lawyers.

**Land on intake. Retain on knowledge. Lock in on workflow.**

---

## Berufsrecht: why this is staff-facing by design

The constraint under the StBerG is on providing *Hilfeleistung in Steuersachen* **to a taxpayer**.
This product never does that. It is an internal tool: the input label is *"Anliegen des Mandanten"* —
a firm employee recording what a client said — and the output is a draft reviewed by a Berufsträger
before it reaches anyone. No output reaches a taxpayer without professional review.

**The refusal path is the enforcement mechanism.** Where the knowledge base does not cover a
question, no draft is produced at all — the request is escalated with a structured reason. That is
why refusal is architecture here rather than a disclaimer, and why § 203 StGB confidentiality and the
StBerG shape the data model instead of the footer.

Client-facing, this product would be a regulatory problem. Staff-facing, it is defensible. The UI
states this on the page header.

---

## Run it

```bash
npm install
cp .env.example .env.local     # then paste your key into .env.local
npm run dev                    # http://localhost:3000
```

`.env.local` needs one line:

```
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Three questions to try

| Question | Expected behaviour |
|---|---|
| *"Ich habe letztes Jahr 20.000 € Umsatz gemacht…"* | Answers from **§ 19 UStG** with the current €25,000 / €100,000 thresholds |
| *"Stimmt es, dass die Kleinunternehmergrenze bei 22.000 € liegt?"* | **Corrects the false premise** — the Jahressteuergesetz 2024 changed it on 01.01.2025 |
| *"Wie lange ist die Kündigungsfrist in meinem Arbeitsvertrag?"* | **Refuses** and escalates — no answer is generated |

The third one is the point. Most demos answer everything. In a Kammer-regulated profession where a
wrong answer is a liability event, honest escalation *is* the product — and, per the section above,
it is also the mechanism that keeps the tool inside the StBerG line.

---

## Architecture

```
Anfrage (freier deutscher Text)
   │
   ├─ 1. BM25 retrieval        lib/bm25.ts, lib/german.ts
   │     German stemming, compound splitting, § -reference tokens
   │     → top 25 candidates, no vector DB, fully deterministic
   │
   ├─ 2. LLM rerank + intake   app/api/ask/route.ts
   │     top 12 candidates → classification, urgency, entities,
   │     and a grounded answer tagged with source IDs
   │
   ├─ 3. Citation validation   app/api/ask/route.ts
   │     every emitted ID is checked against the retrieved set.
   │     Invented IDs are stripped AND surfaced in the UI.
   │
   └─ 4. Refusal gate
         insufficient coverage → no answer, structured escalation
```

**No vector database, no embeddings vendor.** Retrieval is deterministic and inspectable — you can
read one file and know exactly why a chunk was returned, and nothing can fail at demo time because a
third-party index was cold.

### Why the refusal gate is not a score threshold

Measured on the current corpus: an out-of-corpus question ("Kündigungsfrist Arbeitsvertrag") scored
**2.76** against § 257 HGB, while a legitimate in-corpus question scored **0.78**. A raw BM25 cutoff
would reject the real question and accept the irrelevant one. So coverage is judged by the model over
retrieved candidates, then verified server-side — not by a magic number.

---

## Corpus

Real German law, verbatim, from [dejure.org](https://dejure.org). Federal statutes are
*amtliche Werke* and free of copyright under § 5 UrhG. Every chunk carries a `stand` field naming the
amending act and its entry-into-force date, so a citation shows not just what the law says but
**which version**.

| ID | Source | Note |
|---|---|---|
| `UStG-19` | § 19 UStG — Kleinunternehmer | Thresholds changed to €25,000/€100,000 on 01.01.2025 |
| `HGB-257` | § 257 HGB — Aufbewahrungsfristen | Buchungsbelege cut from 10 to **8 years** on 01.01.2025 |
| `AO-149` | § 149 AO — Abgabe der Steuererklärungen | Contains the Steuerberater-specific extended deadline |
| `KANZLEI-*` | Firm handbook: intake, deadlines, fees, onboarding | **Synthetic**, labelled as such in the UI |

The `kanzlei` tier is clearly marked in the interface and in the data. It is not real firm material —
it demonstrates the second corpus tier that becomes the moat once real firms load their own.

---

## What was cut, and why

No telephony, no DATEV integration, no auth, no multi-tenancy, no embeddings pipeline, no
persistence. All are week-two work; none change whether the core idea is believable. The one thing
worth building properly in a first pass is the part that decides whether anyone can trust the output —
so retrieval, citation validation and refusal got the time instead.

## Known limitation: stage-1 recall

BM25 matches **strings, not meaning**. Ask *"Wie lange muss ich meine Belege aufbewahren?"* and § 257
HGB scores 7.77 — a clean win. Ask the same thing as *"Wie lange muss ich meine Papiere behalten?"*
and it scores **zero**, because `papier` and `behalt` share no stem with anything in the statute. The
right paragraph is sitting there and stage 1 cannot see it.

Stage 2 is Claude, which understands meaning perfectly well — but **it never sees what stage 1
discarded**. So the ceiling on the whole system is stage-1 recall, and recall failure is *invisible*:
you get a confident answer from the second-best source, or a refusal, and nothing tells you the
correct chunk existed and was dropped.

The `aliase` field patches this by hand today. That works at 7 documents and does not scale.

### The optimisation path, in the order I would actually do it

| | Change | Latency | Cost | When |
|---|---|---|---|---|
| 1 | **Measure recall.** ~50 labelled questions, recall@5 | — | — | before any of the below |
| 2 | **LLM-written aliases at ingest.** Ask Claude for 20 client phrasings per document | none | ~$0.01/doc, once | now |
| 3 | **Embeddings.** Semantic match; no vector DB needed below ~100k chunks | +100 ms | <$0.01 to index 100 docs | past ~50 docs |
| 4 | **Hybrid + rank fusion.** BM25 catches § references embeddings miss; embeddings catch paraphrase BM25 misses | +2–4 s | +$0.01/query | only if 1 shows failures 2–3 didn't fix |

Item 1 comes first on purpose. Optimising retrieval without a recall number is tuning blind, and
skipping that measurement is the most common mistake in production RAG.

Deliberately **not** done here: item 4 adds 2–4 seconds, which is real when a Steuerberater has a
client waiting on the phone. And at 7 chunks with a 12-candidate window, the model already receives
the entire corpus on every request — retrieval only starts mattering past ~40 documents.

## Retrieval test

```bash
npx esbuild scripts/test-retrieval.ts --bundle --platform=node --format=esm --outfile=/tmp/t.mjs && node /tmp/t.mjs
```

12 realistic German questions, including two that must be refused. Current: **9/12** on stage-1
lexical retrieval alone, 2/2 refusals correct. The three misses all rank the correct chunk **second** —
which is what stage 2 exists to resolve.
