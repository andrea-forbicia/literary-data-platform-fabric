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
