# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.2.6, step 5.2 complete. `nb_silver_openlibrary` applies the subset filter (D2 reviewed and kept, D37): a fiction subject is `fiction`, `novel(s)`, `stories` or `tales` as a whole word, without `nonfiction` or `novelist(s)`, and a work with `history and criticism` or `criticism and interpretation` is excluded. Run on the 1% sample: 111 works in the subset; outside it 376,879 without a year, 38,911 outside the period, 2,204 without subjects, 2,893 without a fiction subject, 4 as criticism. 89.5% of the works with a fiction subject have no year. The subset keeps 121 bridge pairs, 115 authors, 58 ratings and 727 reading log entries; the events of works missing from the works dump are dropped (D37 amends D36). The subsets (`subset_works`, `subset_authors`, `subset_work_authors`, `subset_ratings`, `subset_reading_log`) stay cached in the session, no `dbo` table yet.
- **Next step:** 5.3.1, the incremental load: deduplicate the source, then MERGE works and authors on the source key, updating only more recent revisions; ratings and reading log fully overwritten (D3). This is the first write of the Open Library `dbo` tables. Notes for the next steps:
  - Before 5.3, explain the concepts (MERGE on Delta, revision as a change marker) and point to the Microsoft Learn pages, as for every new piece.
  - A birth year of 2016 and the order of birth and death years are plausibility checks of phase 8 (step 8.3); the bridge pairs and events without a work or author are counted by step 8.2.
  - The Spark advisor flags data skew when reading staging (step 5.2.5): a topic for phase 11.
  - `docs/setup.md` has no silver section yet: the run order (`nb_staging_openlibrary` before `nb_silver_openlibrary`) goes there in step 5.5.
- **Fabric trial expiry date:** around 2027-02-06 (52 days left on 2026-12-16, as shown in the Fabric interface).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the default lakehouse of a notebook exported from the target workspace (`docs/setup.md`, check 4), and the first log line of every ingestion run (workspace, default lakehouse, value set).
  - Claude reads the run logs in the app's built-in browser (screenshots: the text of the cells does not reach the text tools); running and deploying stay with the user.
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
