# Metrics

Real measured numbers only. Every value has its date and the context in which it was measured.

## Deployment

| Date | Command | Target | Items | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-15 | `fab deploy` (CLI 1.9.0, fabric-cicd 1.5.0) | development workspace | 2 lakehouses, 1 warehouse | about 5 s | First deployment: the items already existed and were updated, not created. |
| 2026-12-15 | `fab deploy` (same) | development workspace | same | about 5 s | Second run: same item IDs, no copies. |
| 2026-12-15 | `fab deploy` (same) | main workspace, empty | 2 lakehouses, 1 warehouse, 1 notebook, 3 folders | about 39 s | First deployment to an empty workspace: every item created. Most of the time is spent waiting for the Warehouse and the SQL analytics endpoints. |

Durations are read from the timestamps of the deployment log, from the loading of the configuration to the end of the deployment.
