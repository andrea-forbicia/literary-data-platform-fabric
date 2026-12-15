# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment (steps done; pull request and main deployment still to do)
- **Last completed step:** 3.8. First version of `docs/setup.md`, linked from the README.
- **Next step:** end of phase 3: pull request of `feat/phase-3-environment-2` with a review in a new session, merge, then deployment from `main` to the main workspace (creates `dim_date` and `vl_literary`, activates the value set `main`: check `environment = main` with the context cell). Then phase 4.
  - The sample size and the names of the Open Library dump files are not in `vl_literary` yet: they are added in phase 4, when the sample method is decided and the file names are verified.
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the log of the context cell of the notebook in the target workspace.
  - The context cell of `nb_bronze_openlibrary` is a check for steps 3.6 and 3.7: replace it with the download logic in phase 4 (CLAUDE.md: no test cells left in the saved code).
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
  - The four Open Library dumps total 5.05 GB: the download in phase 4 needs confirmation.
