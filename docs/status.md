# Current status

Update this file at the end of every session.

- **Current phase:** 4 - Ingestion (bronze), complete (PR #7 merged, deployed and loaded in the main workspace). Phase 5 not started.
- **Last completed step:** 4.5. Bronze loaded in the development workspace: Gutenberg catalogue (`Files/gutenberg/2026-11-08/`) and the four Open Library dumps of 2026-11-30 (`Files/openlibrary/2026-11-30/`, 5.05 GB, about 17 min), each folder with `_manifest.json`; a rerun downloads nothing. Documentation: `docs/setup.md` step 7, `docs/architecture.md`, `docs/learning/phase-4.md`.
- **Next step:** PR #7 merged and deployed from `main` to the main workspace on 2026-12-15; checks 1 to 4 of `docs/setup.md` passed (schemas `dbo`, value set `main`, notebooks bound to the `lh_bronze` of the main workspace). Bronze loaded in the main workspace on 2026-12-15 (same folders and sizes as development, about 24 min for Open Library). Phase 4 is complete: next is phase 5 (cleaning, silver), starting with its concepts and open choices.
  - The sample size is added to `vl_literary` in phase 5, where the sample is taken (D19).
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the default lakehouse of a notebook exported from the target workspace (`docs/setup.md`, check 4), and the first log line of every ingestion run (workspace, default lakehouse, value set).
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
