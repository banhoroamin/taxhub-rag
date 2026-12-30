# How references grow with the corpus: 2026-12-30

Our corpus, then with whole federal laws added in a random order (`eval/datasets/faiss-benchmark-laws.json`). Counted by paragraph (§); a reference to an Absatz of the own paragraph is left out. Three numbers in a cell: median / 95th percentile / highest. Produced by `python -m domains.steuer.reference_growth`.

| Passages | Laws | Forward: paragraphs a passage cites, if any | Of those, present | Of those our corpus cites, present | Backward: passages that cite a paragraph | The same for the 23 statutes of our corpus |
|---:|---:|---:|---:|---:|---:|---:|
| 475 | 5 | 2 / 8 / 20 | 29% | 29% | 4 / 22 / 51 | 2 / 19 / 51 |
| 5,781 | 64 | 1 / 7 / 75 | 84% | 53% | 2 / 9 / 59 | 3 / 32 / 52 |
| 15,090 | 113 | 1 / 7 / 75 | 90% | 55% | 2 / 7 / 59 | 3 / 32 / 52 |
| 51,774 | 385 | 1 / 8 / 263 | 95% | 99% | 2 / 12 / 120 | 18 / 57 / 65 |

## Reading

The question was whether following references gets better or worse when documents are added.

- **Forward stays level.** A passage that cites other paragraphs cites 1 or 2 of them, with 475
  passages as with 51,774, and 95 in 100 passages cite at most 8. The highest numbers are lists, not
  arguments: one passage cites 263 paragraphs.
- **More of the targets are there.** Of what our own corpus cites, 29% is indexed today, 53% to 55%
  with some 60 to 110 laws picked by chance, 99% with all 385. The step at the end is the UStG,
  EStG, HGB and StBerG coming in, which chance put after the 15,090: which laws are added matters
  more than how many. The share over all passages (84% and more) looks better than it is, because
  most references stay inside their own law.
- **Backward grows, for the paragraphs people ask about.** The typical cited paragraph has 4
  passages citing it in our corpus alone and 2 at every larger size. The statutes of our corpus are
  not typical: their median goes from 2 to 18, the 95th percentile from 19 to 57. With three places
  to fill, that is a search of its own.

So the expectation holds: forward references cost the same and reach more, backward ones need to be
ranked. The report does not show that answers get better. That needs questions on a larger corpus.

What the numbers leave out: articles (the Basic Law, introductory acts), references to the books of
the Social Code by their number in words ("Fünftes Buch Sozialgesetzbuch"), and laws called by a
name that is not their title. All of these make forward look slightly smaller.
