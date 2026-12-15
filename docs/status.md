# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment (in progress)
- **Last completed step:** 3.6. What the CLI exports and deploys is in `docs/architecture.md` (Deployment). The default lakehouse of the notebooks is replaced at deployment (D13), checked in both workspaces; the Warehouse tables are deployed from a SQL database project (D14), tried in the development workspace.
- **Next step:** 3.7, the variable library with the value sets `sample` and `full`. The pull request of `feat/phase-3-environment-2` is opened at the end of phase 3; then deployment from `main` to the main workspace (creates `dim_date`). Note: `fab deploy` activates the value set named like the target environment (`dev`, `main`), which does not match `sample` and `full` (D8): to be decided in 3.7.
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Sign-in and `fab deploy` work on this tenant (steps 3.3 to 3.5).
  - For `docs/setup.md` (step 3.8): `fab` is only on the PATH after activating `.venv` (`.\.venv\Scripts\Activate.ps1`). On Windows the "Interactive with a web browser" sign-in opens the Windows account picker (WAM), not a browser; from a terminal embedded in another app the picker may stay hidden, so sign in from a normal PowerShell window.
  - For `docs/setup.md` (step 3.8): export notebooks with `--format .py` (Fabric Git source format; the default is `.ipynb`). In that format a blank markdown line is `# ` with a trailing space; `#` alone is dropped by Fabric, so editors must not trim trailing whitespace in `notebook-content.py`. Close a notebook in the browser before a deployment: an open editor can save an older version over the deployed one (it happened once; the second time Fabric asked which version to keep).
  - The deployment log does not report how many `find_replace` rules matched: a wrong `find_value` deploys without errors. The check is the log of the context cell of the notebook in the target workspace.
  - The context cell of `nb_bronze_openlibrary` is a check for steps 3.6 and 3.7: replace it with the download logic in phase 4 (CLAUDE.md: no test cells left in the saved code).
  - Fabric notebook sessions log in UTC: write the dates of the phase 4 manifest in UTC explicitly.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - The Fabric CLI cannot get a token for the Warehouse SQL endpoint (`AADSTS65002`: its first-party app is not preauthorized for Azure SQL), so queries on the Warehouse run in the Fabric SQL editor. To be reconsidered in phase 7.
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
  - The four Open Library dumps total 5.05 GB: the download in phase 4 needs confirmation.
