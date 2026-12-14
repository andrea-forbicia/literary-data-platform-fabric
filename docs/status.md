# Current status

Update this file at the end of every session.

- **Current phase:** 3 - Environment (in progress)
- **Last completed step:** 3.2. The two workspaces exist and are assigned to the trial capacity.
- **Next step:** 3.3, in progress: the CLI is installed and the configuration is written in `deploy/`; the sign-in is still to be done.
- **Fabric trial expiry date:** around 2027-02-06 (about 54 days left on 2026-12-14).
- **Open notes:**
  - The tenant blocks the connection to GitHub: the code is deployed with the Fabric CLI (D11). Not tried yet on this tenant.
  - Trial capacity of size FTL64 (64 CU); region not recorded yet.
  - By default the CLI deploys the Warehouse without its tables: try it in phase 3 before building on it (D6, D11).
  - Before writing any data, verify that the notebooks in the development workspace write to the lakehouses of that workspace (D10).
  - The licence of the Gutenberg catalogue metadata is not verified: `www.gutenberg.org` is blocked in Italy at DNS level.
  - The four Open Library dumps total 5.05 GB: the download in phase 4 needs confirmation.
