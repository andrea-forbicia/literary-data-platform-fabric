# Decisions

Technical and scope decisions, one record per decision: context, decision, alternatives considered, consequences. New decisions are appended at the end; a decision that changes is marked as superseded, not deleted.

The numbering is independent from the one in `literary-data-platform`.

## D1. Theme of the analysis: readers and availability

- **Status:** accepted (step 1.1, 2026-12-14)
- **Context:** the questions the platform answers decide which data is needed, the grain of the fact tables and the dimensions.
- **Decision:** focus on what is read and rated, and on whether free availability on Project Gutenberg goes together with more reading. The questions are in `docs/requirements.md`.
- **Alternatives considered:**
  - *Catalogue and coverage* (works per author and period, completeness of the data). Less data to download and simpler, but the measures would be almost only counts of catalogue records, which makes a weak star schema and report.
- **Consequences:**
  - Ratings and reading log are needed, with a larger volume to load.
  - The link between the two sources is required to answer two of the four questions, so its quality must be measured.
  - The contents of the two dumps must be verified before the design (step 1.3).

## D2. Subset: fiction 1800-1930, filtered on works only

- **Status:** accepted (step 1.6, 2026-12-14)
- **Context:** the open source version plans English-language fiction from about 1800 to 1930. Open Library works have no language, and about half of the works read in a first check have no publication year. Language is only on editions, in a dump of 12.7 GB.
- **Decision:** filter the works on year and fiction subject, without the editions dump. The scope becomes fiction 1800-1930, with no guarantee on the language. Project Gutenberg is not filtered by language either, so that a work in another language is not reported as unavailable when its text exists.
- **Alternatives considered:**
  - *Add the editions dump.* Language and missing years could be recovered from the editions, so the filter would be faithful and fewer works would be lost. It means 12.7 GB more, in a gzip file that Spark reads with a single task, on a trial capacity that expires.
- **Consequences:**
  - The sources to download stay at about 5 GB.
  - Works without a year or without subjects are lost. The results describe the works that Open Library documents well, probably the better known ones. The loss is measured in phase 5.
  - The README must not describe the subset as English-language.
  - The same filter must be adopted by `literary-data-platform`, otherwise the two versions cannot be compared.
