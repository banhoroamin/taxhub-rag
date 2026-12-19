/** Paths shared by the build and eval scripts.
 *
 *  npm runs scripts with the package directory (apps/web) as cwd. The corpus sources and the
 *  evaluation set are not part of the web app: they live at the repository root, where the Python
 *  service reads them too. Resolve everything from here instead of trusting cwd-relative strings.
 */

import { existsSync } from "node:fs";
import { join, resolve } from "node:path";

export const WEB_ROOT = process.cwd();
export const REPO_ROOT = resolve(WEB_ROOT, "..", "..");

if (!existsSync(join(REPO_ROOT, "corpus")) || !existsSync(join(REPO_ROOT, "eval"))) {
  throw new Error(
    `Repository root not found from ${WEB_ROOT}. Run this through npm from apps/web ` +
      `(or with npm --prefix apps/web from the root).`,
  );
}

/** Source documents (statutes, guidance, firm handbook). */
export const KORPUS_QUELLEN = join(REPO_ROOT, "corpus");
/** Generated index the app bundles at build time. Generated, never edited by hand. */
export const KORPUS_JSON = join(WEB_ROOT, "data", "corpus.json");
export const GOLDEN_SET = join(REPO_ROOT, "eval", "datasets", "golden.jsonl");
export const EVAL_RUNS = join(REPO_ROOT, "eval", "runs");
/** References the Python ports are tested against, written by scripts/export-parity.ts. */
const FIXTURES = join(REPO_ROOT, "services", "rag", "tests", "fixtures");
export const TOKENS_FIXTURE = join(FIXTURES, "tokens-ts.json");
export const RANKINGS_FIXTURE = join(FIXTURES, "rankings-ts.json");
