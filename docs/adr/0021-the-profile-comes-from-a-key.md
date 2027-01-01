# 0021. Until there is a login, a key makes a caller staff

- Status: Accepted
- Date: 2027-01-01
- Roadmap: Phase 3, carries out ADR 0006 point 5

## Context

ADR 0006 wants the profile from the authenticated session, never from the request. The service needs a profile now; logins
come in Phase 4.

## Decision

- `Authorization: Bearer <key>` with the key of `TAXHUB_STAFF_KEY` is staff. No header is a client.
- A wrong key is refused, not treated as a client: staff with a typing error would get fewer passages and not know why.
- With no key configured, nobody can be staff. A key that is too short stops the service at the start.
- An unknown field in the body is refused, so `{"profile": "staff"}` cannot look as if it had worked.
- The web server holds the key, never the browser.

## Alternatives considered

- **A profile field in the request, to be replaced later.** Simplest, and exactly the hole ADR 0006 closes.
- **Logins now.** Needs users, sessions and a place to keep them, before there is a screen to log in to.

## Consequences

- One key for all staff: nobody can be told apart or locked out alone. Good enough on one machine, not for a deployment.
- `rag/api/auth.py` is the only place to change when logins come.
