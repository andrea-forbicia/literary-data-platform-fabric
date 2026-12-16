# Metrics

Real measured numbers only. Every value has its date and the context in which it was measured.

## Deployment

| Date | Command | Target | Items | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-15 | `fab deploy` (CLI 1.9.0, fabric-cicd 1.5.0) | development workspace | 2 lakehouses, 1 warehouse | about 5 s | First deployment: the items already existed and were updated, not created. |
| 2026-12-15 | `fab deploy` (same) | development workspace | same | about 5 s | Second run: same item IDs, no copies. |
| 2026-12-15 | `fab deploy` (same) | main workspace, empty | 2 lakehouses, 1 warehouse, 1 notebook, 3 folders | about 39 s | First deployment to an empty workspace: every item created. Most of the time is spent waiting for the Warehouse and the SQL analytics endpoints. |
| 2026-12-15 | `fab deploy` with `enable_warehouse_definition_publish` | development workspace | same, plus the SQL project of `wh_gold` (1 table) | about 50 s | The Warehouse alone takes about 35 to 40 s: the schema of the project is compared with the Warehouse. |
| 2026-12-15 | `fab deploy` (same, from `main`) | main workspace, with lakehouses and notebook already there | variable library created, warehouse with `dim_date` created, 2 lakehouses and 1 notebook updated | about 76 s | The Warehouse alone took about 57 s (`dim_date` created). Existing items kept their IDs. |
| 2026-12-15 | `fab deploy` (same, from `main` after the merge of phase 4) | main workspace | variable library, warehouse, 2 lakehouses and the 3 bronze notebooks, all updated | about 74 s | The Warehouse alone took about 57 s. Check 4 of `docs/setup.md` passed: `nb_bronze_openlibrary` points to `lh_bronze` and to the main workspace. |

Durations are read from the timestamps of the deployment log, from the loading of the configuration to the end of the deployment.

## Ingestion (bronze)

| Date | Source | File | Size | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-15 | Project Gutenberg, PGLAF mirror | `pg_catalog.csv.gz` (`Last-Modified` 2026-11-08 22:43:51 UTC) | 5,602,458 bytes | 23.5 s | Development workspace, pure Python notebook. A second run skipped the file. |
| 2026-12-15 | Open Library, archive.org (dump 2026-11-30) | `ol_dump_ratings_2026-11-30.txt.gz` | 9,543,143 bytes | 2.4 s | Development workspace. Dumps downloaded one after the other, smallest first. |
| 2026-12-15 | same | `ol_dump_reading-log_2026-11-30.txt.gz` | 128,147,516 bytes | 33.0 s | |
| 2026-12-15 | same | `ol_dump_authors_2026-11-30.txt.gz` | 793,263,272 bytes | 415.8 s | |
| 2026-12-15 | same | `ol_dump_works_2026-11-30.txt.gz` | 4,123,004,703 bytes | 553.2 s | |
| 2026-12-15 | same, whole run | 4 dumps | 5,053,958,634 bytes | about 17 min (13:58:11 to 14:15:03 UTC) | Includes the `HEAD` requests. No retry was needed. |
| 2026-12-15 | Open Library, rerun | 4 dumps | nothing downloaded | about 10 s (14:25:58 to 14:26:08 UTC) | Step 4.4: every file skipped; files and manifest unchanged (same modification times). |
| 2026-12-15 | Project Gutenberg, PGLAF mirror | `pg_catalog.csv.gz` (same snapshot) | 5,602,458 bytes | 21.1 s | Main workspace. Durations of the main workspace are read from `_manifest.json`. |
| 2026-12-15 | Open Library, archive.org (dump 2026-11-30) | `ol_dump_ratings_2026-11-30.txt.gz` | 9,543,143 bytes | 2.6 s | Main workspace. |
| 2026-12-15 | same | `ol_dump_reading-log_2026-11-30.txt.gz` | 128,147,516 bytes | 8.5 s | Main workspace. |
| 2026-12-15 | same | `ol_dump_authors_2026-11-30.txt.gz` | 793,263,272 bytes | 679.9 s | Main workspace. |
| 2026-12-15 | same | `ol_dump_works_2026-11-30.txt.gz` | 4,123,004,703 bytes | 741.5 s | Main workspace. |
| 2026-12-15 | same, whole run | 4 dumps | 5,053,958,634 bytes | about 24 min (15:37:56 to 16:01:56 UTC) | Main workspace. Same sizes as the development workspace; authors and works were slower than there (download speed from archive.org varies between runs). |

## Cleaning (silver)

| Date | Notebook | Step | Input | Result | Duration | Notes |
|---|---|---|---|---|---|---|
| 2026-12-15 | `nb_silver_gutenberg` | 5.1.1 | `pg_catalog.csv.gz`, snapshot 2026-11-08 | 79,769 records, 79,769 distinct ebook IDs, 10,943 titles with a line break, 165 without authors | about 4.4 s for the read and the counts | Development workspace. Same numbers as `docs/dataset.md`. Spark session started in 9.7 s. |
| 2026-12-15 | `nb_silver_gutenberg` | 5.1.2 | same snapshot | 79,769 records, matching `docs/dataset.md`; with the expected value changed on purpose to 79,770 the run stopped with `ValueError` | about 4.7 s for the read and the counts | Development workspace (D23). |
| 2026-12-16 | `nb_silver_gutenberg` | 5.1.3 | same snapshot | 78,518 records of type `Text` kept and written to `dbo.pg_books`; 1,251 discarded: Sound 1,114, Dataset 89, Image 33, MovingImage 8, Collection 4, StillImage 3. 0 ebook IDs missing or not converted, 0 issued dates missing or not converted | about 11.7 s for the cell, of which about 10.4 s for the write and the count of the table | Development workspace (D24, D25). `spark.sql.ansi.enabled` = `false` in the session. |
| 2026-12-16 | `nb_silver_gutenberg` | 5.1.4 | same snapshot, 78,518 `Text` records | 109,121 author entries in 78,387 books written to `dbo.pg_book_authors`: 29,815 with a role, 92,315 with life dates, 91,113 with a birth year (437 before the common era), 89,260 with a death year, 0 with an empty name. 14 entries end with digits that are not life dates and stay in the name (for example `Battalion, 5th`, `jin shi 1053`) | about 6.4 s for the write and the count of the table | Development workspace (D26, D27). Before the code, a profiling run on the same records measured the forms of roles and dates used in D26 and D27. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.1 | `ol_dump_ratings_2026-11-30.txt.gz` (9,543,143 bytes), 1 partition | `staging.ol_ratings_raw`: 1,080,014 rows, 1 file, 14,976,769 bytes | 9.9 s for the copy | Development workspace (D28 to D30). Write settings of the session: `spark.microsoft.delta.optimizeWrite.enabled` not set, `spark.sql.parquet.vorder.default` = `false`. No line with fewer fields in any dump. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.1 | `ol_dump_reading-log_2026-11-30.txt.gz` (128,147,516 bytes), 1 partition | `staging.ol_reading_log_raw`: 13,503,908 rows, 1 file, 198,912,107 bytes | 29.1 s |  |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.1 | `ol_dump_authors_2026-11-30.txt.gz` (793,263,272 bytes), 6 partitions | `staging.ol_authors_raw`: 15,635,340 rows, 6 files, 1,769,179,684 bytes | 85.1 s |  |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.1 | `ol_dump_works_2026-11-30.txt.gz` (4,123,004,703 bytes), 31 partitions | `staging.ol_works_raw`: 42,129,289 rows, 31 files, 8,480,770,820 bytes | 298.0 s | Read by a single task: the gzip file cannot be split. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.1 | 4 dumps, 5,053,958,634 bytes | 4 tables, 10,463,839,380 bytes in total | about 8 min (10:28:58 to 10:36:51 UTC), counts included | The Delta copy is 1.5 to 2.2 times the gzip files: Parquet compresses the JSON text less than gzip. Files of about 270 to 300 MB for works and authors. |
