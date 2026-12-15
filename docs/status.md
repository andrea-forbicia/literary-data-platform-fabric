# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment, complete. Next: phase 4 - Ingestion (bronze).
- **Last completed step:** end of phase 3. PR #6 merged; `main` deployed to the main workspace on 2026-12-15: `vl_literary` created with the value set `main` active, `dim_date` created in `wh_gold`, existing items updated with the same IDs. The context cell logs the main workspace, `lh_bronze` of the main workspace and `vl_literary.environment = main`.
- **Next step:** phase 4. Before starting: new concepts, Microsoft Learn pages, open choices (CLAUDE.md).
  - The sample size is added to `vl_literary` in phase 5, where the sample is taken (D19).
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the log of the context cell of the notebook in the target workspace.
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
