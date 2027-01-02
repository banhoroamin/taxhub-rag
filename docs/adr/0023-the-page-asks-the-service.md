# 0023. The page asks the service, and falls back to its own search

- Status: Accepted
- Date: 2027-01-02
- Roadmap: Phase 3, step 4

## Context

The app ranked with its own BM25, showed internal passages to everybody, and sent each question to a paid API. The service filters,
ranks better and writes with a local model (ADR 0020 to 0022). The paid model also sorted each request by subject and urgency, which
the service does not do.

## Decision

- `/api/ask` only calls the service's `/answer`. The app calls no paid model to answer any more.
- The app is for staff, so its server sends the staff key. Without a key it is a client, and the page says so.
- The service is off, slow or answers nonsense: the app shows passages from its own corpus and asserts nothing. It shows internal ones
  only if it has a key and the service did not refuse it.
- Subject and urgency come from keyword rules in the app. The page says so and asks to check them.
- A source opens as its whole document (`GET /documents/{id}`), with the cited section highlighted. An internal document asked for by a
  client answers 404, like one that does not exist.
- The service loads the local model in a thread of its own, at its start and whenever it is gone. A question meanwhile gets its passages
  at once.
- The page says above every answer that its claims are not yet checked against their sources.

## Alternatives considered

- **A second call to the local model for subject and urgency.** Probably better. Seconds more per question, on a card that is full.
  Comes back with model routing at the end of Phase 3.
- **Keep the paid model as a fallback.** A question would leave the house because a local machine is switched off (§ 203 StGB).
- **Only the cited section, as before.** Whether an Absatz supports a claim often depends on its neighbours.
- **A longer timeout instead of loading beforehand.** Loading took 115 seconds on a card that held the search models. Nobody waits that long.

## Consequences

- **The first example on the page is answered wrongly, every time.** "Ich habe letztes Jahr 20.000 Euro Umsatz gemacht und rechne dieses
  Jahr mit 40.000 Euro. Muss ich jetzt Umsatzsteuer ausweisen?" Qwen says that 20,000 is above 25,000, so yes. The law says no. Asked as
  "Bin ich noch Kleinunternehmer?", it answers correctly. The cited paragraph is the right one and every number has a source, so the
  evaluation by code (ADR 0022) would count this answer as right. Checking claims, the next step, has to catch it. The example stays.
- Answers took 12 to 35 seconds in the page, longer than the 9 seconds measured with the card to itself.
- The page no longer lists facts and open questions extracted from a request.
- The draft of an e-mail still uses the paid API, on a click, and says so.
- Keyword rules miss urgency without the usual words: "two weeks to hand in receipts" counts as not urgent.
