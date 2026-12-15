# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment (in progress)
- **Last completed step:** 3.4. `lh_bronze`, `lh_silver` (both schema-enabled, `defaultSchema` = `dbo`) and `wh_gold` exist in the development workspace, created in the interface; their minimal definitions are in `fabric/` (D12).
- **Next step:** 3.5, first `fab deploy` to the development workspace: it must update the three items, not create copies.
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). The sign-in works on this tenant; `fab deploy` is not tried yet.
  - For `docs/setup.md` (step 3.8): `fab` is only on the PATH after activating `.venv` (`.\.venv\Scripts\Activate.ps1`). On Windows the "Interactive with a web browser" sign-in opens the Windows account picker (WAM), not a browser; from a terminal embedded in another app the picker may stay hidden, so sign in from a normal PowerShell window.
  - `fab export` (CLI 1.9.0) cannot export Lakehouse and Warehouse items: their definitions are written by hand (D12).
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - By default the CLI deploys the Warehouse without its tables: try it in phase 3 before building on it (D6, D11).
  - Before writing any data, verify that the notebooks in the development workspace write to the lakehouses of that workspace (D10).
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
  - The four Open Library dumps total 5.05 GB: the download in phase 4 needs confirmation.
