# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** review of the phase 5 code (2026-12-17, done in the same session at the owner's request, not in a new one). It led to D46 (Open Library MERGE also updates the same revision when a column differs), D47 (no ordinal in the century rule of the year), D48 (MERGE counts from the MERGE commit), D49 (one row per key right after parsing), guards on null MERGE keys and empty events, and the shared helpers in `nb_silver_common`; every fix was rerun in the development workspace with unchanged counts (`docs/metrics.md`). Before it, 5.5 completed phase 5 in the development workspace. Step 5.5 added the table of rows read, discarded and written to `docs/metrics.md`, section 8 (Load silver) to `docs/setup.md` and the study note `docs/learning/phase-5.md`. Step 5.4: The rerun of the whole silver chain on 2026-12-17 (staging, then `nb_silver_openlibrary`; `nb_silver_gutenberg`) gave the same rows, files and bytes in staging and no new Delta version in any silver MERGE (`docs/metrics.md`). Step 5.3 (complete): `nb_test_silver_merge` tests the silver MERGE on a synthetic second snapshot (D43), built from `dbo` and merged into copies in the schema `test` (D44): every check passed (inserts, higher, lower and null revisions, deletes, bridge pairs, `<=>` on a null column, idempotent second MERGE, empty-source guard), and the schema `test` was dropped. The shared functions moved to `nb_silver_common`, included with `%run` (D45); the two silver notebooks gave the same counts after the refactor. Load rules of step 5.3: MERGE with the Delta Python API (D38), bridges merged whole (D39), null revision updated (D40), Gutenberg change by `<=>` (D41), hard delete of disappeared records (D42).
- **Next step:** merge the pull request of phase 5, deploy from `main` to the main workspace and run the silver chain there (`docs/setup.md`, step 8; staging writes about 10.5 GB to OneLake). Then phase 6 (source integration). Notes for the next steps:
  - The first real new Open Library dump (expected in January) is recorded in `docs/metrics.md` as the check on real changes (D43).
  - A repeated `ebook_id` stops `nb_silver_gutenberg` (step 5.3.1, D24).
  - A birth year of 2016 and the order of birth and death years are plausibility checks of phase 8 (step 8.3); the bridge pairs and events without a work or author are counted by step 8.2.
  - Many DataFrames of `nb_silver_openlibrary` stay cached until the end of the run (works, authors, parsed records, events): harmless on the 1% sample, to be measured and released with `unpersist` in phase 11 (review of phase 5).
  - The Spark advisor flags data skew when reading staging (step 5.2.5) and in the load cell (step 5.3.1): a topic for phase 11.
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
