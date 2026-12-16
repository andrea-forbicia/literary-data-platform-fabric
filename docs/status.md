# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.1.4, which closes step 5.1 (Project Gutenberg). `nb_silver_gutenberg` writes `dbo.pg_books` (78,518 `Text` records, D24, D25) and `dbo.pg_book_authors` (109,121 entries, key `ebook_id` and `author_position`): every contributor with its role (D26), the life dates as source text and every stated birth or death year, BCE as negative (D27). 14 entries keep digits in the name (for example `jin shi 1053`) and are counted with a warning.
- **Next step:** 5.2.1, read the Open Library `.gz` files, repartition and save as Delta. Open choices of phase 5 still to make: how the Open Library sample is taken, where unreadable records go, where the Delta copy of the `.gz` files is stored.
  - The sample size is added to `vl_literary` in phase 5, where the sample is taken (D19).
- **Fabric trial expiry date:** around 2027-02-06 (53 days left on 2026-12-16, as shown in the Fabric interface).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the default lakehouse of a notebook exported from the target workspace (`docs/setup.md`, check 4), and the first log line of every ingestion run (workspace, default lakehouse, value set).
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
