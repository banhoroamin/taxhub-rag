/** The one place the Claude model id is set.
 *
 *  Both API routes and the key check import it, so a model change is a one-line diff that is
 *  easy to review and to tie to an evaluation run. Changing it is a generation change: it needs a
 *  before/after report on the golden set (CLAUDE.md, rule 3), not just a green build.
 */
export const MODELL = "claude-sonnet-5";
