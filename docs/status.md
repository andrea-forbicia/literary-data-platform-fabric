# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment (in progress)
- **Last completed step:** 3.5. Two deployments to the development workspace kept the same item IDs (no copies). Round trip done with `nb_bronze_openlibrary`: created in Fabric, exported, edited in the repository, deployed, edited in Fabric, exported again; the deployed notebook is identical to the repository.
- **Next step:** 3.6, in progress. Done: `deploy/parameter.yml` replaces the default lakehouse IDs of the notebooks (D13), tested in the development workspace. To do: intermediate pull request and merge, deployment from `main` to the empty main workspace (lakehouses created with schemas? notebook bound to the main `lh_bronze`? check with the log of the context cell), then the Warehouse tables and the list of what the CLI exports and deploys.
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
  - By default the CLI deploys the Warehouse without its tables: try it in phase 3 before building on it (D6, D11).
  - Before writing any data, verify that the notebooks in the development workspace write to the lakehouses of that workspace (D10).
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
  - The four Open Library dumps total 5.05 GB: the download in phase 4 needs confirmation.
