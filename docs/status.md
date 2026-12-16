# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.3.2, records that disappear from the snapshot: hard delete (D42). Every silver MERGE (`ol_works`, `ol_authors`, `ol_work_authors`, `pg_books`, `pg_book_authors`) deletes the rows the source no longer holds, and an empty source stops the run instead of emptying the table. Step 5.3.1 (D38 to D41) loads works and authors with a MERGE on the latest revision, the bridges whole, ratings and reading log with an overwrite (D3), Gutenberg with a MERGE that updates only changed rows. Rerun on the same snapshot: no MERGE wrote a new version, counts unchanged (111 works, 115 authors, 121 pairs, 58 ratings, 727 reading log entries; 78,518 books, 109,121 book authors).
- **Next step:** 5.3.3, test the MERGE with two snapshots, or with a second sample built for the purpose and declared as such: inserts, updates and deletes have not been seen on real changes yet. Notes for the next steps:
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
