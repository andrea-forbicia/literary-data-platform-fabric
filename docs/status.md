# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.2.5. `nb_silver_openlibrary` samples ratings and reading log with the same hash of the work key as the works (`in_sample`), types them with `try_cast` and checks rating, shelf and date; invalid rows are discarded and counted, events of works missing from the works dump are kept for the "Unknown" work of gold (D36). Run: 11,376 ratings and 144,207 reading log entries, 0 discarded; 116 ratings and 1,303 entries of missing works. Before it: 5.2.3 years (D34), 5.2.4 bridge `work_authors` (D35). Works, authors, bridge, ratings and reading log stay cached in the session, no `dbo` table yet.
- **Next step:** 5.2.6, apply the subset filter, counting the works lost for a missing year or missing subjects. Notes for the next steps:
  - Only 10.5% of the sampled works have `first_publish_date` (47.9% on the first rows of `docs/dataset.md`): the subset filter will lose most works, so D2 may need to be reconsidered once the loss is counted. The cause is missing dates, not unreadable ones (5.2.3).
  - The filter also decides what happens to the authors, bridge pairs and events of the works outside the subset.
  - A birth year of 2016 and the order of birth and death years are plausibility checks of phase 8 (step 8.3); the bridge pairs and events without a work or author are counted by step 8.2.
  - `docs/setup.md` has no silver section yet: the run order (`nb_staging_openlibrary` before `nb_silver_openlibrary`) goes there in step 5.5.
- **Fabric trial expiry date:** around 2027-02-06 (53 days left on 2026-12-16, as shown in the Fabric interface).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the default lakehouse of a notebook exported from the target workspace (`docs/setup.md`, check 4), and the first log line of every ingestion run (workspace, default lakehouse, value set).
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
