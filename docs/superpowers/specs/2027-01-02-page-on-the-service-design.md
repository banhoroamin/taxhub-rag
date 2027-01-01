# The page asks the service, and shows a cited paragraph where it stands

- Date: 2027-01-02
- Roadmap: Phase 3, step 4 of 7
- ADRs: 0006 (two profiles), 0020 to 0022 (the service, the key, the form of an answer). 0023 records this step.
- Status: approved by the owner on 2027-01-02, with option A

## Intent

The app still searches with its own BM25, does not filter internal passages, and sends every question to a paid API. The
service does all of this better and locally. The page should use it, and show a source so that a reader can check it.

## Goals

- The page shows an answer as the service gives it: claims, each with its numbered sources.
- A click on a source opens the whole paragraph, with the cited Absatz highlighted and in view.
- The service is off: the passages found are shown, nothing is asserted, the page never breaks.
- The page says what it does not know: claims are not yet checked against their sources.

## Non-goals

- Checking claims (step 5), prompts per profile and "partly covered" (step 6), streaming and a model that sorts requests (step 7).
- The draft of an e-mail stays as it is, with the paid API, and only on a click. A login comes in Phase 4.

## Approaches: subject and urgency

They came from the paid model; the service does not return them.

- **A. Keyword rules,** already in the app for its fallback. No time, no memory. Misses rare wordings, and the page loses the
  extracted facts and open questions.
- **B. A second call to the local model.** Probably better, to be measured. Seconds more per question, on a card that is full.

Chosen by the owner: **A**. The page says that the sorting is automatic.

## Design

```
browser → /api/ask      → service POST /answer          → claims and passages
        → /api/dokument → service GET  /documents/{id}  → all sections the caller may see
                          service off: the app's own corpus, same filter
```

**`GET /documents/{id}`.** The sections of one document in their order, without those hidden from the caller. Unknown and entirely
hidden look the same: 404. Nothing says that a section was left out, since that alone would tell a client that it exists.

**Profile.** The app is for staff. It sends `TAXHUB_STAFF_KEY` from the server, never to the browser. Without a key it is a client
like any other and says so.

**What the page shows:**

| From the service | On the page |
|---|---|
| `answered` | claims with their sources |
| `refused` | escalation, as today |
| `passages` (no model wrote) | passages, banner, nothing asserted |
| not reachable, too slow, key refused, other form | passages from the app's own BM25, banner with the reason |
| `invented`, `removed` | shown |
| mode `hybrid` or `bm25` | a line saying that the search was limited |

**The fallback fails closed.** It shows internal passages only if the app has a key and the service did not refuse it.

**The question** is sent over an encrypted connection or to this machine only, and never logged.

## Measuring

The ranking and the answers were measured in steps 2 and 3 and do not change. Here: tests for each line of the table, the five examples
of the page in the browser with the service on, then off.
