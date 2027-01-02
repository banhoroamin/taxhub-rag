# The page on the service: implementation plan

> Carried out in one session by its author. Steps use checkboxes.

**Goal:** the page shows the service's claims and sources, highlights the cited Absatz in its paragraph, and survives without the service.

**Spec:** `docs/superpowers/specs/2027-01-02-page-on-the-service-design.md`

**Constraints:** UI in German, code in English comments; no paid call in tests or CI; no question in a log; the key never reaches the
browser; no machine name in the code; mypy strict, ruff, `tsc --noEmit`.

## Review focus

- An internal section asked for by its document id, by a client: as if it did not exist.
- A wrong key: no internal passage from the fallback either.
- A service that answers 200 with another form, or with HTML: fallback, not a broken page.
- A claim naming a source that is not among the passages: cannot be opened, must not crash.
- A document of 185 sections: the cited one is in view when the panel opens.

## Tasks

### 1. Service: a whole document
Files: `rag/api/documents.py`, `rag/api/app.py`, `rag/api/__main__.py`, `tests/test_api.py`
- [x] Tests: order, staff and client, unknown and hidden alike, wrong key
- [x] `Documents(chunks).sections(document_id, audience) -> list[Chunk]`; `document` on each passage

### 2. One contract for two languages
Files: `tests/fixtures/service-answers.json`, `tests/test_api.py`
- [x] Example answers of `/answer` and `/documents`; Python checks that the service still has this form, TypeScript reads them

### 3. App: ask the service
Files: `lib/dienst.ts`, `lib/einordnung.ts`, `lib/extraktiv.ts`, `lib/types.ts`, `app/api/ask/route.ts`,
`app/api/dokument/[id]/route.ts`, `app/api/draft/route.ts`, `scripts/test-dienst.ts`
- [x] Tests with a small HTTP server for every line of the table, and for the filter of the fallback
- [x] The paid call for answers is removed

### 4. Page
Files: `app/page.tsx`, `components/Antwort.tsx`, `components/Quellenfenster.tsx`
- [x] Claims with numbered sources, panel with the highlighted section, keyboard and small screens

### 5. Added on the way: the model is loaded before it is asked
Files: `rag/models/writer.py`, `pause.py`, `remote.py`, `tests/test_writer.py`
- [x] In the first live test the model never became ready: loading took 115 s, and a question hung up after 45
- [x] `LoadedFirst`, `StillLoading`; a question meanwhile gets its passages at once

### 6. Check and document
- [x] Five examples in the browser, service on and off
- [x] ADR 0023, README, CLAUDE.md, ROADMAP, CI
