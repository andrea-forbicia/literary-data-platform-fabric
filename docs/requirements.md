# Requirements

The questions the platform must answer. They drive the data model: a source, a column or a table that serves none of them is out of scope.

**Theme:** readers, and the free availability of books (D1 in `docs/decisions.md`).
**Scope:** fiction first published between 1800 and 1930 (D2 in `docs/decisions.md`), not the whole of Open Library.

## Questions

| # | Question | Measure | Grouped by | Needs |
| --- | --- | --- | --- | --- |
| Q1 | Which works and authors are read the most? | Reading log entries on the "already read" shelf | Work, author | Reading log, works, authors |
| Q2 | How do ratings change with the decade of first publication? | Average rating and number of ratings | Decade of publication | Ratings, works |
| Q3 | Are works available on Project Gutenberg read more than the others? | "Already read" entries per work (median and average) | Available on Gutenberg: yes or no | Reading log, works, link between the sources |
| Q4 | What share of the works is available on Project Gutenberg? | Linked works / all works in the subset | Decade of publication, author | Works, link between the sources |

## Definitions and limits

- **Read** means the "already read" shelf. Books that users want to read or are reading are counted separately, never added to it.
- **An average rating is always shown with the number of ratings.** Works with few ratings are excluded from rankings; the threshold is chosen on the real data.
- **A work with several authors** counts once in the totals and once for each of its authors in the rankings by author.
- **Q3 shows an association, not a cause.** Famous books are both more read and more likely to be on Gutenberg.
- **Q3 and Q4 depend on the matching.** A missed match makes an available work look unavailable, so both are read together with the precision and recall of phase 6.
- **Available on Project Gutenberg** means that at least one ebook holds the work, whole or in part, in any language (D61): a work present only in translation counts as available.
- **Only works with a year and a fiction subject are included.** They are probably the better known ones, so the results do not describe all the fiction of the period.
- **Open Library users are not all readers.** The results describe the activity on that site only.

## Assumptions

Checked on 2026-12-14, details in `docs/dataset.md`.

| Assumption | Result |
| --- | --- |
| Ratings and reading log refer to a work, and the reading log tells the shelves apart | Confirmed (step 1.3) |
| The year of first publication is available on works, with few missing values | Only in part: available on works, but missing in about half of the rows read (step 1.4) |
| The subset filter (English-language fiction) can be applied to works without the editions dump | Not confirmed: works have no language (step 1.4). The language filter was dropped (D2) |
