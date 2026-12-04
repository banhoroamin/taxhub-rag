# Golden set

`golden.jsonl` holds 65 evaluation cases, one JSON object per line. It is the source of truth for
retrieval and generation quality.

## Fields

| Field | Meaning |
|---|---|
| `id` | `q001`…`q065` |
| `type` | `answerable`, `exact_ref`, `multi_hop`, `false_premise`, `out_of_corpus`, `injection` |
| `register` | `colloquial` (client wording) or `formal` (statute wording) |
| `question` | The question, in German |
| `expected_behavior` | `answer`, `correct_premise` or `refuse` |
| `expected_docs` | Documents that answer it. Document-level on purpose: survives any chunking change |
| `expected_spans` | Paragraph or section that answers it (`UStG-19#abs3`): measures citation precision |
| `key_facts` | Facts a correct answer must contain, in the corpus language |
| `reviewed` | `true` once the case went through the process below and the owner accepted it |
| `notes` | Why the case exists, and what a wrong answer would look like |

## How it was reviewed

The owner is not a German tax adviser, so a full expert review by hand was not available. The
process below is what was done instead; it is stated here so nobody reads `reviewed: true` as more
than it is.

1. **Drafting** with AI help, from the corpus text only (2026-12-03).
2. **Independent model review** in a separate conversation, instructed to judge only against the
   corpus text, never from general knowledge. 38 of 65 cases were corrected: underspecified
   questions (buyer status, place of a trade fair, new vs existing client) and paraphrased key
   facts that had dropped the decisive condition. The reviewer was itself checked and was wrong
   twice (§ 13b Abs. 8, StBVV billing unit).
3. **Mechanical checks**: every `expected_spans` entry resolves to a paragraph of the corpus, and its
   document is in `expected_docs`.
4. **Official-text verification**: every statute in the corpus was diffed word by word against
   gesetze-im-internet.de, and every legal reference inside the synthetic firm handbook was
   checked. This found one outdated statute (§ 149 AO, amended 01.09.2026) and one wrong reference
   in the handbook (§§ 3, 4 StBerG instead of §§ 1, 2).
5. **Human spot check** (2026-12-04) of the 10 riskiest cases (demo questions, multi-hop, date
   arithmetic, partial coverage, assumptions): for each, the owner checked against the cited
   passage that the expected behaviour is supported by the text. 23 of 23 checks passed; one
   decision taken (q006: flag the `entsprechend` ambiguity instead of deciding it).
6. All 65 cases then set to `reviewed: true`.

Known limits: 101 of 131 key facts are paraphrases rather than verbatim quotes, checked by models
and the spot check only. Statements about real law that are not in the corpus (for example the EGAO
transitional deadlines) are out of scope by design.

## Adding cases

New cases start with `reviewed: false`. A change to an existing case is reviewed the same way.
When the corpus grows, an out-of-corpus case that becomes answerable is updated, not deleted.
