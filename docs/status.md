# Current status

Update this file at the end of every session.

- **Current phase:** 5 - Cleaning (silver), on branch `feat/phase-5-silver`. Phase 4 complete (PR #7 merged, deployed and loaded in the main workspace).
- **Last completed step:** 5.2.2. The staging copy moved to the new notebook `nb_staging_openlibrary`, which also writes a `snapshot` column (D33). `nb_silver_openlibrary` now reads `staging` only: it checks that every staging table has one snapshot, takes 1% of the works with `xxhash64` of the key (`openlibrary_sample_percent` in `vl_literary`, D31), keeps the authors named by them with a semi-join, parses the JSON with explicit schemas and writes unreadable records to `staging.ol_rejected` (D32). Run: 421,002 works and 385,229 authors, 0 rejected; a temporary cell with six broken lines got the expected reasons. Works and authors stay cached in the session, no `dbo` table yet.
- **Next step:** 5.2.3, normalise `first_publish_date`, `birth_date` and `death_date` to a year. Notes for the next steps:
  - Only 10.5% of the sampled works have `first_publish_date` (47.9% on the first rows of `docs/dataset.md`): the subset filter of 5.2.6 will lose most works, so D2 may need to be reconsidered once the loss is counted.
  - 482 works have an author entry with no `author` field (`{"type": {"key": "/type/author_role"}}`), and 40 author keys named by works are not in the authors dump: step 5.2.4 decides what the bridge does with them.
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
