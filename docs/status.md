# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.3.1, the incremental load. Open Library works and authors are deduplicated on the latest revision and merged on their key, updating a matched row only for a higher revision or a null one (D40); the bridges are merged whole on their key and lose the pairs the source no longer names (D39); ratings and reading log are overwritten (D3); Gutenberg replaces the overwrite of D25 with a MERGE that updates a row only when a column differs with `<=>` (D41). The MERGE uses the Delta Python API and creates the table empty first (D38). First run on the 1% sample: 111 works, 115 authors, 121 pairs inserted, 58 ratings and 727 reading log entries written; on Gutenberg the MERGE changed nothing and wrote no new Delta version.
- **Next step:** 5.3.2, what to do with records that disappear from the new snapshot. Notes for the next steps:
  - Works, authors and `pg_books` do not delete anything yet; the bridges already delete their missing pairs (D39). If 5.3.2 keeps the disappeared records, the delete condition of the bridges must be restricted (D39, consequences).
  - A repeated `ebook_id` stops `nb_silver_gutenberg` (step 5.3.1, D24).
  - A birth year of 2016 and the order of birth and death years are plausibility checks of phase 8 (step 8.3); the bridge pairs and events without a work or author are counted by step 8.2.
  - The Spark advisor flags data skew when reading staging (step 5.2.5) and in the load cell (step 5.3.1): a topic for phase 11.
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
