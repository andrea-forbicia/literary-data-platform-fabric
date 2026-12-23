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
| 2026-12-16 | `nb_staging_openlibrary` | 5.2.1, rerun | same 4 dumps | Same rows and files as the first run; `ol_works_raw` 8,482,913,419 bytes, `ol_authors_raw` 1,769,869,115, `ol_reading_log_raw` 198,950,124, `ol_ratings_raw` 14,980,292 | about 8 min (11:18:52 to 11:27:00 UTC); works 301.9 s | Development workspace. The copy moved to its own notebook, with the column `snapshot` (D33). The constant column adds about 2.1 MB (0.03%) to the works table. |
| 2026-12-16 | `nb_staging_openlibrary` | 5.2.1, second rerun | same 4 dumps | Same rows, files and bytes as the rerun above, for every table | from the ratings written at 11:41:02 to the works counted at 11:48:10 UTC (start of the run not logged); works 295.3 s | Run by mistake: the overwrite gave identical tables, no duplicates. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.2 | staging, snapshot 2026-11-30; `openlibrary_sample_percent` = 1 | Works: 421,002 of 42,129,289 in the sample (0.999%), all `/type/work`, all readable; 44,127 with `first_publish_date` (10.5%), 207,546 with subjects (49.3%), 398,041 with authors (94.5%), 0 without title; 482 (0.11%) with an author entry without a key. Authors: 385,269 distinct keys named by the works, 385,229 found, all `/type/author` and readable; 16 without name, 76,868 with `birth_date` (20.0%), 34,459 with `death_date` (8.9%); 40 keys not in the authors dump. `staging.ol_rejected`: 0 rows. Every revision and `last_modified` converted | about 81 s (11:30:18 to 11:31:39 UTC): 18 s for the snapshot check, 37 s for the works, 21 s for the authors | Development workspace (D31, D32, D33). The author entry without a key is `{"type": {"key": "/type/author_role"}}`, with no `author` field. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.2, checks | 6 test lines written by hand; the readable works of the sample | Each test line got its reason: `missing_json`, `invalid_json`, `schema_mismatch` (`subjects` as a string instead of a list), `missing_key`, `key_mismatch`, and none for the valid one. 0 values of `first_publish_date`, `subjects` and `authors` present in the JSON (`get_json_object`) and null after `from_json` | | Temporary cell, not saved. In Spark 3.5 a field of the wrong type sends the whole record to `_corrupt_record`, with every field null, instead of only nulling that field. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.3 | the readable works and authors of the 1% sample, snapshot 2026-11-30 | `first_publish_date`: 44,123 of 44,127 give a year, from 1100 to 2020; 4 after the snapshot (`9711`, `9999`, `9701`, `9998`). `birth_date`: 76,315 of 76,868 give a year (99.3%), from -640 to 2016; 417 a period of activity or a century, 136 with no year (`19..`, `19??`, `15`, `?`). `death_date`: 33,417 of 34,459 give a year (97.0%), from -570 to 2026; 1,000 with no year (`,`, `.`, `)`), 42 a century | about 4 s for the counts of the cell (13:01:01 to 13:01:04 UTC) | Development workspace (D34). The per-reason counts add up to the texts counted in step 5.2.2. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.4 | `author_keys` of the 421,002 readable works of the 1% sample, snapshot 2026-11-30 | 457,525 author entries; 511 without a key and 12 repeated pairs dropped; `work_authors`: 457,002 pairs of 397,561 works. 564 pairs (0.12%) name 40 author keys not found among the authors, kept | about 2 s for the counts after the bridge (13:29:03 to 13:29:05 UTC) | Development workspace (D35). 457,525 - 511 - 12 = 457,002. Of the 398,041 works with authors, 480 have only entries without a key, so 397,561 reach the bridge. The 40 missing keys are named on average by 14 works each. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.5 | `staging.ol_ratings_raw` (1,080,014 rows) and `staging.ol_reading_log_raw` (13,503,908 rows), 1% sample on the work key, snapshot 2026-11-30 | Ratings: 11,376 in the sample, 0 discarded, 11,376 kept (ratings 4: 5,993, 5: 3,436, 3: 1,107, 1: 475, 2: 365, from the profiling); 116 (1.0%) of 63 works missing from the works dump, kept. Reading log: 144,207 in the sample, 0 discarded, 144,207 kept (Want to Read 119,372, Already Read 17,021, Currently Reading 7,770, Stopped Reading 44); 1,303 (0.9%) of 311 missing works, kept. Dates from 2018-06-20 (ratings) and 2017-10-27 (reading log) to 2026-11-30, all `yyyy-MM-dd` | about 1 s for the ratings and 3 s for the reading log after the sample count; about 16 s in all (14:11:08 to 14:11:24 UTC) | Development workspace (D36). The sample holds 1.05% of the ratings and 1.07% of the reading log entries. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.6, profiling | the 421,002 readable works of the 1% sample, snapshot 2026-11-30 | 44,123 with a year: 854 before 1800, 38,057 after 1930, 5,212 from 1800 to 1930. In the period, 3,008 with subjects and 135 with a subject matching the broad pattern `fiction\|novel\|stories\|tales\|romance` (lowercase). Over all years, 207,546 with subjects and 19,197 with a matching subject, of which 17,089 (89%) without a year. Most frequent matching subjects in the period: `fiction` 73, `juvenile fiction` 14, `fiction, general` 12, `fiction, historical, general` 12, `regimental histories` 11. Most frequent subjects in the period: `history` 482, `description and travel` 132, `politics and government` 91, `biography` 90, `fiction` 73, `history and criticism` 59 | | Development workspace, temporary cell, not saved (D2 reviewed). The pattern has false matches without word boundaries (`regimental histories`, `cucurbitales`, `archives départementales`) and subjects about writers or languages (`american novelists`, `romance literature`); `history and criticism` is a separate subject, so a check on single subjects cannot see it next to `fiction`. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.2.6 | the 421,002 readable works of the 1% sample and their bridge, authors and events, snapshot 2026-11-30; period 1800-1930 | Works: 111 in the subset; outside it 376,879 `no_year`, 38,911 `outside_period`, 2,204 `no_subjects`, 2,893 `no_fiction_subject`, 4 `criticism` (sum 421,002). 18,061 works with a fiction subject in any year: 16,156 (89.5%) without a year, 1,790 outside the period. Most frequent fiction subjects in the subset: `Fiction` 72, `Juvenile fiction` 14, `Fiction, historical, general` 12, `Fiction, general` 11. Bridge: 121 of 457,002 pairs; authors: 115 of 385,229; ratings: 58 of 11,376; reading log: 727 of 144,207. Events of works missing from the works dump dropped with the subset: 116 ratings, 1,303 reading log entries | about 9 s for the cell (15:01:14 to 15:01:23 UTC) | Development workspace (D37). The broad pattern of the profiling gave 135 works in the period: 20 fewer with whole words and exclusions, and 4 more removed as criticism (`Victorian novelists`, `The English novel`, `Five masters; a study in the mutations of the novel`, and `Aurélia`, probably an edition with criticism: the case foreseen in D37). The Spark advisor flagged data skew on two stages of step 5.2.5 (max task 14.28 MB against a mean of 3.57 MB; 127.2 MB against 23.7 MB), when reading staging: a topic for phase 11. |
| 2026-12-16 | `nb_silver_gutenberg` | 5.3.1, first run | catalogue snapshot 2026-11-08, `dbo.pg_books` and `dbo.pg_book_authors` already written by the overwrite of D25 | `dbo.pg_books`: 78,518 source rows, no repeated `ebook_id`; the MERGE wrote no new version (no insert, update or delete), 78,518 rows in the table. `dbo.pg_book_authors`: 109,121 source rows; the MERGE wrote no new version, 109,121 rows in the table | about 18 s for the `pg_books` cell (typing, key check and MERGE, 15:47:35 to 15:47:53 UTC), about 10 s for the `pg_book_authors` MERGE (15:47:56 to 15:48:07 UTC) | Development workspace. A Delta MERGE that changes no row commits no version, so the history shows nothing: the first idempotence check of D41 (`<=>` on the non-key columns). |
| 2026-12-16 | `nb_silver_openlibrary` | 5.3.1, first run | the subset of step 5.2.6, 1% sample, snapshot 2026-11-30; `dbo` tables not existing before the run | `dbo.ol_works`: 111 rows, one per key; MERGE version 1, 111 inserted, 0 updated, 0 deleted. `dbo.ol_authors`: 115 rows, one per key; MERGE version 1, 115 inserted. `dbo.ol_work_authors`: MERGE version 1, 121 inserted, 0 deleted. `dbo.ol_ratings`: 58 rows written. `dbo.ol_reading_log`: 727 rows written | 43.97 s for the load cell (15:51:18 to 15:52:00 UTC) | Development workspace. Version 0 of each merged table is the empty table created by `createIfNotExists`. The Spark advisor flags data skew on two jobs of the cell (max task 14.28 MB, mean 3.57 MB, skewness 1.73 on one stage), as in step 5.2.5: a topic for phase 11. |
| 2026-12-16 | `nb_silver_gutenberg` | 5.3.2, rerun with the delete | catalogue snapshot 2026-11-08, same as the run of step 5.3.1 | `dbo.pg_books`: 78,518 source rows; the MERGE wrote no new version, 78,518 rows in the table. `dbo.pg_book_authors`: 109,121 source rows; the MERGE wrote no new version, 109,121 rows in the table | 19.68 s for the `pg_books` cell, 13.27 s for the `pg_book_authors` cell | Development workspace. Same snapshot, so no record disappeared: no delete, and the counts are those of step 5.3.1. |
| 2026-12-16 | `nb_silver_openlibrary` | 5.3.2, rerun with the delete | the subset of step 5.2.6, 1% sample, snapshot 2026-11-30, same as the run of step 5.3.1 | `dbo.ol_works` 111, `dbo.ol_authors` 115, `dbo.ol_work_authors` 121 rows: each MERGE wrote no new version. `dbo.ol_ratings` 58 and `dbo.ol_reading_log` 727 rows rewritten | 33.85 s for the load cell (16:20:17 to 16:20:50 UTC) | Development workspace. Second run on the same snapshot: no insert, update or delete, the same counts as step 5.3.1. |
| 2026-12-16 | `nb_silver_gutenberg`, `nb_silver_openlibrary` | 5.3.3, rerun after the refactor of D45 | same snapshots as step 5.3.2 | Every MERGE wrote no new version: `pg_books` 78,518, `pg_book_authors` 109,121, `ol_works` 111, `ol_authors` 115, `ol_work_authors` 121 rows; `ol_ratings` 58 and `ol_reading_log` 727 rewritten | not measured | Development workspace. The shared `nb_silver_common` (`%run`) gives the same counts as the code it replaced. |
| 2026-12-16 | `nb_test_silver_merge` | 5.3.3 | **SYNTHETIC** second snapshot (D43), built from the `dbo` tables and merged into copies in the schema `test` (D44) | Every check passed. Works: 111 source rows (one older copy) gave 110 after `latest_revision`; MERGE 1 inserted, 3 updated (2 higher revisions, 1 null revision), 2 deleted, 110 rows; the lower revision kept its revision 3 and its title. Bridge: 119 source rows, 1 inserted, 0 updated, 3 deleted (2 pairs of the removed works, 1 author removed), 119 rows. Second MERGE: works 1 updated (the null revision, as D40 accepts), bridge no new version. Books: 1 inserted, 2 updated (title, language turned null), 2 deleted, 78,517 rows; the book with a null language in both snapshots not updated. Book authors: 109,120 source rows, 1 inserted, 1 updated, 2 deleted, 109,120 rows. Second MERGE of both: no new version. An empty source stopped the MERGE with `ValueError` and left 78,517 rows. Schema `test` dropped at the end | 59.07 s for the Gutenberg cell; the whole run from about 16:48:50 to 16:50:51 UTC | Development workspace. Synthetic data, not a real change of the sources. The Spark diagnostics list the expected `ValueError` of the empty-source check. |
| 2026-12-17 | `nb_staging_openlibrary` | 5.4, rerun of the silver chain | same 4 dumps, snapshot 2026-11-30 | Same rows, files and bytes as the reruns of step 5.2.1: `ol_ratings_raw` 1,080,014 rows, 1 file, 14,980,292 bytes; `ol_reading_log_raw` 13,503,908, 1 file, 198,950,124; `ol_authors_raw` 15,635,340, 6 files, 1,769,869,115; `ol_works_raw` 42,129,289, 31 files, 8,482,913,419 | about 8.5 min (ratings written at 08:31:01, works counted at 08:39:21 UTC); ratings 10.0 s, reading log 29.7 s, authors 85.9 s, works 352.8 s | Development workspace. The cell header shows 3 min 4 s, which does not match the log timestamps; the timestamps are recorded. |
| 2026-12-17 | `nb_silver_gutenberg` | 5.4, rerun of the silver chain | same catalogue as step 5.3.1 | Text 78,518 records kept, 1,251 discarded (Sound 1,114, Dataset 89, Image 33, MovingImage 8, Collection 4, StillImage 3), 0 without ebook ID or issued date. MERGE wrote no new version: `pg_books` 78,518, `pg_book_authors` 109,121 rows (in 78,387 books) | MERGE cells 22 s and 13 s | Same 14 author entries with unparsed digits as before. |
| 2026-12-17 | `nb_silver_openlibrary` | 5.4, rerun of the silver chain | staging tables of snapshot 2026-11-30, rewritten by the rerun above | Every MERGE wrote no new version: `ol_works` 111, `ol_authors` 115, `ol_work_authors` 121 rows; `ol_ratings` 58 and `ol_reading_log` 727 rewritten | load cell 47 s (08:43:47 to 08:44:35 UTC) | Started after the end of staging. The rewritten staging tables gave the same silver tables: the chain is idempotent on the same snapshot. |
| 2026-12-17 | `nb_silver_openlibrary` | review of phase 5, rerun after D46 | the subset of step 5.2.6, snapshot 2026-11-30 | With the combined update condition (`revision_condition`), every MERGE wrote no new version: `ol_works` 111, `ol_authors` 115, `ol_work_authors` 121 rows; `ol_ratings` 58 and `ol_reading_log` 727 rewritten | load cell from 08:08:21 to 08:08:58 UTC | Development workspace. Same rules and same snapshot: the condition of D46 adds no update, so the load stays idempotent. |
| 2026-12-17 | `nb_test_silver_merge` | review of phase 5, rerun after D46 | **SYNTHETIC** second snapshot (D43), with one more case: a work with the same revision and `first_publish_year` + 1 | Every check passed. Works: MERGE 1 inserted, 4 updated (2 higher revisions, 1 null revision, 1 same revision with a changed year), 2 deleted, 110 rows; the same-revision work got the new year and kept revision 2; the lower revision kept revision 3 and its title. Second MERGE of the works: 1 updated (the null revision). Bridge, books and book authors as in step 5.3.3. Schema `test` dropped | about 2 min (09:10 to 09:12:29 UTC) | Development workspace. Synthetic data. With the condition of D40 alone, the same-revision case would have counted 3 updates and kept the old year. |
| 2026-12-17 | `nb_silver_openlibrary` | review of phase 5, profiling of the ordinal rule | the readable works and authors of the 1% sample, snapshot 2026-11-30 | Values that only the ordinal part of `NOT_A_YEAR` (`\b\d+(?:st\|nd\|rd\|th)\b`) kept without a year: `first_publish_date` 0; `birth_date` 15, of which 13 with a year of 4 digits (for example `9th April 1893`, `1st January, 1947`, `Feb 15th, 1913`) and 2 without (`4th`, `8th B.C.`); `death_date` 6, all with a year (for example `December 2nd 2008`, `9th May 1998`) | about 2 s | Development workspace, temporary cell, not saved (D47). |
| 2026-12-17 | `nb_silver_openlibrary` | review of phase 5, rerun after D47 | the readable works and authors of the 1% sample, snapshot 2026-11-30 | Year rule: `first_publish_date` 44,123 texts give a year (unchanged); `birth_date` 76,328 give a year (+13 from step 5.2.3), 402 `activity_or_century` (-15), 138 `no_year` (+2: `4th`, `8th B.C.`); `death_date` 33,423 give a year (+6), 36 `activity_or_century` (-6), 1,000 `no_year` (unchanged). Load: every MERGE wrote no new version (`ol_works` 111, `ol_authors` 115, `ol_work_authors` 121 rows); `ol_ratings` 58 and `ol_reading_log` 727 rewritten | load cell from about 09:37:00 to 09:37:47 UTC | Development workspace. The changes match the profiling of D47 exactly. None of the 19 recovered years belongs to an author of the subset, so `dbo.ol_authors` did not change. |
| 2026-12-17 | `nb_silver_gutenberg`, `nb_silver_openlibrary`, `nb_test_silver_merge` | review of phase 5, rerun after D48 | same snapshots as step 5.4; **SYNTHETIC** second snapshot for the test (D43) | Silver: every MERGE wrote no new version, `pg_books` 78,518, `pg_book_authors` 109,121, `ol_works` 111, `ol_authors` 115, `ol_work_authors` 121 rows; `ol_ratings` 58 and `ol_reading_log` 727 rewritten. Test: every check passed with the counts read from the MERGE commit, the same as after D46; schema `test` dropped at 09:55:33 UTC | Gutenberg MERGE cells ended at 09:46:00 and 09:46:14 UTC; Open Library load cell from about 09:49:16 to 09:50:22 UTC | Development workspace. No auto compaction in these sessions, so the MERGE commit is also the last commit: the run checks that the new lookup finds it. |
| 2026-12-17 | `nb_staging_openlibrary`, `nb_silver_gutenberg`, `nb_silver_openlibrary`, `nb_test_silver_merge` | review of phase 5, rerun after the minor fixes (D49, shared helpers, guards) | same snapshots as step 5.4; **SYNTHETIC** second snapshot for the test (D43) | Staging: same rows, files and bytes as step 5.4 (`ol_ratings_raw` 1,080,014 rows, 14,980,292 bytes; `ol_reading_log_raw` 13,503,908, 198,950,124; `ol_authors_raw` 15,635,340, 1,769,869,115; `ol_works_raw` 42,129,289, 8,482,913,419). Open Library: `latest_revision` right after parsing logged 421,002 works and 385,229 authors, one row per key, so no duplicate key in the sample; every MERGE wrote no new version (`ol_works` 111, `ol_authors` 115, `ol_work_authors` 121); `ol_ratings` 58 and `ol_reading_log` 727 rewritten. Gutenberg: every MERGE wrote no new version (`pg_book_authors` 109,121). Test: every check passed, including the new null-key guard on `ol_works` and `pg_books` | staging from about 10:03:10 to 10:11:04 UTC (works 296.6 s); Open Library load cell 10:16:27 to 10:16:59 UTC; test ended 10:20:34 UTC | Development workspace. The helpers moved to `nb_silver_common` give the same staging tables. |
| 2026-12-17 | silver chain: `nb_silver_gutenberg`, `nb_staging_openlibrary`, `nb_silver_openlibrary`, `nb_test_silver_merge` | first run in the main workspace, after the merge of PR #8 | bronze of the main workspace: catalogue 2026-11-08, Open Library dump 2026-11-30 | Context line: workspace `literary-data-platform`, default lakehouse `lh_silver`, `vl_literary.environment = main`. Gutenberg: 78,518 `Text` records kept, 1,251 discarded; `pg_books` MERGE version 1, 78,518 inserted; `pg_book_authors` MERGE version 1, 109,121 inserted. Staging: same rows, files and bytes as the development workspace (`ol_works_raw` 42,129,289 rows, 31 files, 8,482,913,419 bytes; `ol_authors_raw` 1,769,869,115; `ol_reading_log_raw` 198,950,124; `ol_ratings_raw` 14,980,292). Open Library: 421,002 works in the sample, one row per key; `ol_works` MERGE version 1, 111 inserted; `ol_authors` 115 inserted; `ol_work_authors` 121 inserted; `ol_ratings` 58 and `ol_reading_log` 727 written. Test: every check passed, schema `test` dropped | Gutenberg MERGE cells ended 10:38:34 and 10:38:48 UTC; staging from about 10:40:12 to 10:48:03 UTC (works 287.7 s); Open Library load cell ended 10:52:24 UTC; test ended 10:56:29 UTC | Main workspace. Same counts as the development workspace: the same bronze files give the same silver tables. |
| 2026-12-17 | `nb_silver_openlibrary` | rerun with `openlibrary_sample_percent` = 5 (D57) | staging tables of snapshot 2026-11-30, unchanged | 2,105,965 readable works in the sample, one row per key (3 without title, 221,015 with `first_publish_date`, 1,038,763 with subjects, 1,990,653 with authors; 2,421 works with an author entry without a key). `dbo.ol_works` MERGE version 2: 514 source rows, 403 inserted, 0 updated, 0 deleted, 514 rows. `dbo.ol_authors` MERGE version 2: 475 source rows, 360 inserted, 475 rows. `dbo.ol_work_authors` MERGE version 2: 565 source rows, 444 inserted, 565 rows. `dbo.ol_ratings` 194 and `dbo.ol_reading_log` 2,474 rows written | from 15:14:43 to 15:18:52 UTC | Development workspace. The sample is nested (D31): the 111 works of the 1% sample stay and are not updated. 514 works against about 550 expected from the 1% run. |

### Rows read, discarded and written (step 5.5)

Summary of the rows above, for the development workspace: Gutenberg catalogue of 2026-11-08, Open Library dump of 2026-11-30, `openlibrary_sample_percent` = 1, subset 1800-1930 (D2, D37). "Out of the sample" and "outside the subset" are not errors: those rows are left out on purpose. "Discarded" are the rows dropped by a rule of silver.

| Silver table | Read | Out of the sample | Discarded | Outside the subset | Written |
|---|---|---|---|---|---|
| `pg_books` | 79,769 catalogue records | not sampled | 1,251 not `Text` (Sound 1,114, Dataset 89, Image 33, MovingImage 8, Collection 4, StillImage 3); 0 without a valid `ebook_id` | not filtered | 78,518 |
| `pg_book_authors` | 109,121 author entries of the 78,518 books (78,387 books have at least one) | not sampled | 0 (no empty name) | not filtered | 109,121 |
| `ol_works` | 42,129,289 rows of `staging.ol_works_raw` | 41,708,287 (421,002 in the sample) | 0 unreadable (`staging.ol_rejected` empty) | 420,891: 376,879 without a year, 38,911 outside the period, 2,204 without subjects, 2,893 without a fiction subject, 4 criticism | 111 |
| `ol_authors` | 15,635,340 rows of `staging.ol_authors_raw` | all but the 385,229 authors named by the sampled works (40 more keys named but not in the dump) | 0 unreadable | 385,114 not named by a subset work | 115 |
| `ol_work_authors` | 457,525 author entries of the sampled works | | 511 without a key, 12 repeated pairs | 456,881 pairs of works outside the subset | 121 |
| `ol_ratings` | 1,080,014 rows of `staging.ol_ratings_raw` | 1,068,638 (11,376 in the sample) | 0 invalid | 11,318, of which 116 of works missing from the works dump | 58 |
| `ol_reading_log` | 13,503,908 rows of `staging.ol_reading_log_raw` | 13,359,701 (144,207 in the sample) | 0 invalid | 143,480, of which 1,303 of works missing from the works dump | 727 |

Durations of the whole silver chain, rerun of step 5.4 (2026-12-17): `nb_staging_openlibrary` about 8.5 min, `nb_silver_gutenberg` MERGE cells 22 s and 13 s, `nb_silver_openlibrary` load cell 47 s. The staging copy is the only slow part, and it runs once per snapshot (D33).

## Source integration (phase 6)

### Roles of the Gutenberg contributors (before step 6.1)

Measured on 2026-12-17 in the SQL analytics endpoint of `lh_silver`, development workspace, Gutenberg catalogue of 2026-11-08, for D50.

| Role | Entries | Books |
|---|---|---|
| none (author) | 79,306 | 75,649 |
| Illustrator | 10,078 | 9,218 |
| Translator | 7,265 | 6,791 |
| Editor | 7,171 | 6,188 |
| Contributor | 2,377 | 1,044 |
| Author of introduction, etc. | 1,224 | 1,188 |
| Compiler | 482 | 448 |
| Commentator | 436 | 388 |
| Annotator | 136 | 133 |
| Dubious author | 123 | 95 |
| Other | 111 | 104 |
| 16 more roles | 88 or fewer each | |

Of the 16 more roles, `Unknown role` has 8 entries in 8 books and `pseudonym` 2 in 2. Books with no entry without a role: 2,869 of 78,518 (3.7%); 75,649 + 2,869 = 78,518.

### Normalisation (step 6.1)

| Date | Notebook | Input | Result | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-17 | `nb_silver_linking`, first run | silver of step 5.4 (Gutenberg 2026-11-08, Open Library 2026-11-30, 1% sample) | Gutenberg: 78,518 books, 0 empty normalised titles; 79,306 author entries without a role in 75,649 books (2,869 books without an author, as in D50), 0 empty names, 0 without a surname. Open Library: 111 works, 0 empty titles; 121 work-author pairs, 0 without a name, 111 works with at least one surname. Non-ASCII values left: 724 Gutenberg titles (mostly Greek and Cyrillic letters), 38 Gutenberg names (modifier letters `ʻ` 21 and `ʾ` 7, letters with a dot below such as `ḥ` 12), 0 Open Library titles, 4 Open Library names (Cyrillic, `ḥ`, `ʹ`, `ʻ`) | Gutenberg cell about 62 s (1 min 1.5 s), Open Library cell about 16 s | Development workspace. The letters with a dot below, `º` and `ª` were added to the accent table, and the modifier letters `ʹ` to `ʿ` are removed like apostrophes (D51). |
| 2026-12-17 | `nb_silver_linking`, second run, with the larger accent table | same | Same counts of books, titles, entries, pairs and works as the first run. Non-ASCII values left: 699 Gutenberg titles (most frequent characters all Greek; examples in Cyrillic, `¾` of "3¾", and old Irish and Greenlandic spellings with letters such as `ḋ`, `ṁ`, `ṫ`), 0 Gutenberg names, 0 Open Library titles, 1 Open Library name (`Максим Горький`) | Gutenberg cell about 55 s, Open Library cell about 18 s | Development workspace. What is left is other alphabets, which D51 does not transliterate, and a few rare letters of titles. |

### Blocking (step 6.2)

| Date | Notebook | Input | Result | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-17 | `nb_silver_linking`, blocking cell | same as step 6.1 (1% sample) | 11,882 candidate pairs out of 8,397,039 in the cross product (75,649 books with a surname × 111 works with a surname), reduction ratio 0.998585; 10,527 books and 108 works with at least one candidate; 108 blocks shared by both sources. Largest blocks (key, books, works, pairs): `S315` 312 × 2 = 624 (Open Library `stevens`, `stevenson`), `B620` 508 × 1 = 508 (`burke`), `W420` 419 × 1 = 419 (`wells`), `J520` 409 × 1 = 409 (`james`), `H400` 368 × 1 = 368 (`hall`). 3 works without a candidate: "The Life of Whitenose Woodchuck" (`Faunus Uncle.`), "Spartak" (`Ts Samoilova`, as read in the log), "Way of revelation" (`Wilfrid Ewart`) | 56 s (56 s 187 ms) | Development workspace. With 111 works the largest block depends on how many Gutenberg books share the code; Soundex keeps 4 characters, so `stevens` and `stevenson` share `S315`. Whether the 3 works without a candidate have a Gutenberg book is checked with the recall in step 6.7. |

### Similarities (step 6.3)

| Date | Notebook | Input | Result | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-17 | `nb_silver_linking`, similarity cell | the 11,882 candidate pairs of step 6.2 (1% sample) | 0 pairs without a title or an author similarity. Title similarity, pairs per bucket of 0.1: 0.0 1,541; 0.1 6,767; 0.2 3,005; 0.3 445; 0.4 59; 0.5 21; 0.6 3; 0.7 1; 0.8 and 0.9 none; exactly 1.0 40. Author similarity: 0.0 174; 0.1 1,061; 0.2 2,523; 0.3 2,203; 0.4 1,840; 0.5 1,503; 0.6 462; 0.7 53; 0.8 32; 0.9 3; 1.0 2,028. At 0.9: title and author 32, title only 8, author only 1,999, neither 9,843. Best title of each of the 108 works with a candidate: 0.1 5; 0.2 19; 0.3 30; 0.4 12; 0.5 3; 1.0 39. Highest partial titles (0.5 to 0.9): "Dotty Dimple's Flyaway" and "Dotty Dimple at Play" 0.71 (same author), "The Scarlet Pimpernel" and "De Roode Pimpernel" 0.61 (author 0.53), "The Scarlet Pimpernel" and "The Elusive Pimpernel" 0.59; the other 12 are also other works of the same or a similar author. Years of the most similar authors, within one year / further apart: all pairs, birth 2,532 / 6,852 of 9,384 with both years, death 2,590 / 5,807 of 8,397; pairs with title similarity >= 0.9, birth 39 / 1 of 40, death 39 / 0 of 39 | 15.7 s for the cell | Development workspace. No pair between 0.71 and 1.0: on this sample the titles are either equal after the normalisation or clearly different. "De Roode Pimpernel" is the Dutch title of the same novel: whether a translation counts as a match is open. |
| 2026-12-17 | `nb_silver_linking`, year veto cell | same 11,882 pairs | Veto (D55): 7,197 of 11,882 pairs vetoed; 1 with title similarity >= 0.9, 21 with only the author >= 0.9. The 9 pairs with title similarity >= 0.9 and a year conflict or an author similarity below 0.9, read by hand: all 9 are the same work. 8 have an author similarity from 0.53 to 0.79 and the same birth and death years in both sources: `emma orczy` and `emmuska orczy orczy` 0.53 (The Scarlet Pimpernel), `gertrude atherton` and `gertrude franklin horn atherton` 0.55, `robert michael ballantyne` and `r m ballantyne` 0.56, `edith anna somerville` and `e oe somerville` 0.62, `margaret oliphant` and `mrs oliphant` 0.65, `mrs o f walton` and `o f walton` 0.71, `mrs burton harrison` and `burton harrison` 0.79, `charles l sir young` and `charles l young` 0.79. 1 is vetoed: "Treasure Valley", `mary esther miller macgregor` in both (author 1.0), born 1872 in Open Library and 1876 in Gutenberg, died 1961 in both | 2.2 s for the cell | Development workspace. The veto as written in D55 loses one true match out of the 40 pairs with an equal title. The author similarity is low on honorifics (`mrs`, `sir`), initials, full middle names and the surname repeated by Gutenberg (`Orczy, Emmuska Orczy, Baroness`). |
| 2026-12-17 | `nb_silver_linking`, year veto cell, after the revision of D55 | same 11,882 pairs | Veto: 6,824 of 11,882 pairs vetoed (373 fewer than the first version); 0 with title similarity >= 0.9 ("Treasure Valley" kept: the death year agrees), 15 with only the author >= 0.9 (6 fewer). The pairs with title similarity >= 0.9 and an author similarity below 0.9 are the same 8 as in the first run, none vetoed | 2.1 s for the cell | Development workspace. |
| 2026-12-17 | `nb_silver_linking`, score cell (D54, `w` = 0.7) | same 11,882 pairs; the similarity and veto cells gave the same counts as the runs above | Score of the 5,058 pairs not vetoed, per bucket of 0.05: 0.0 9; 0.05 47; 0.1 207; 0.15 583; 0.2 874; 0.25 727; 0.3 507; 0.35 602; 0.4 937; 0.45 361; 0.5 119; 0.55 25; 0.6 9; 0.65 7; 0.7 3; 0.75 none; 0.8 1; 0.85 5; 0.9 3; 1.0 32. The 40 pairs with an equal title score from 0.858 ("The Scarlet Pimpernel", author 0.53) to 1.0; the highest other pair scores 0.800 ("Dotty Dimple's Flyaway" and "Dotty Dimple at Play", same author). Among the 10 highest pairs with title similarity < 0.9, two are the same work, read by hand: "No defence" and "No Defense, Complete" (Gilbert Parker, title 0.53, score 0.668) and "Prince Otto" and "Prince Otto, a Romance" (Robert Louis Stevenson, title 0.52, score 0.667); the other 8 are other works of the same author | not recorded | Development workspace. Between 0.800 and 0.858 there is no pair. The two missed matches differ by text after a comma (`, Complete`, `, a Romance`), which the subtitle rule of step 6.1 does not remove, and by a spelling (`defence`, `defense`): no threshold above 0.800 can take them without taking the same-author pairs. |
| 2026-12-17 | `nb_silver_linking`, rerun after D56 (known title tails after a comma) | same 11,882 pairs | Title similarity: 0.0 1,542; 0.1 6,774; 0.2 2,988; 0.3 454; 0.4 59; 0.5 19; 0.6 3; 0.7 1; 0.9 1; 1.0 41. Author similarity unchanged. At 0.9: title and author 34, title only 8, author only 1,997, neither 9,843. Best title of each of the 108 works: 0.1 5; 0.2 18; 0.3 30; 0.4 13; 0.5 1; 0.9 1; 1.0 40. Years, pairs with title similarity >= 0.9: birth 41 / 1 of 42, death 41 / 0 of 41. Veto: same counts (6,824; 0; 15). Score of the 5,058 pairs not vetoed: 0.0 9; 0.05 47; 0.1 208; 0.15 583; 0.2 871; 0.25 729; 0.3 508; 0.35 609; 0.4 920; 0.45 361; 0.5 125; 0.55 27; 0.6 10; 0.65 5; 0.7 3; 0.8 1; 0.85 5; 0.9 4; 1.0 33. "Prince Otto" now has an equal title; "No defence" and "No Defense, Complete" title 0.90, score 0.930. The 42 pairs with title similarity >= 0.9 score from 0.858 to 1.0; the highest other pair still scores 0.800 (Dotty Dimple) | not recorded | Development workspace. Both missed matches of the previous run are recovered and no other pair moved into the gap between 0.800 and 0.858. Normalisation cell: 872 Gutenberg titles lose a tail after a comma, `or` 765, `complete` 76, `a tale` 13, `a novel` 9, `a story` 6, `a romance` 3 (for example `"Bobbie", a Story of the Confederacy` gives `bobbie`, `A Book of Gems, or, Choice selections...` gives `book of gems`); the other Gutenberg counts of step 6.1 unchanged (699 titles with non-ASCII characters left, 0 names). 3 Open Library titles lose a tail, `or` 2 and `a tale` 1 (`The chain of gold, or In crannied rocks` gives `chain of gold`; `Pawnee Bill, the prairie shadower, or, The gold queen's secret` gives `pawnee bill the prairie shadower`: the cut starts at the comma before a known tail, so an earlier comma stays); the other Open Library counts of step 6.1 unchanged (0 titles and 1 name with non-ASCII characters left). |

### Linking with the 5% sample (D57)

| Date | Notebook | Input | Result | Duration | Notes |
|---|---|---|---|---|---|
| 2026-12-17 | `nb_silver_linking` | Gutenberg 2026-11-08; Open Library 2026-11-30, 5% sample (514 works) | Normalisation: Gutenberg as with the 1% sample (872 titles lose a tail). Open Library: 514 works, 0 empty titles, 565 work-author pairs, 0 without a name, 514 works with a surname; 24 titles lose a tail (`or` 20, `a novel` 2, `a romance` 1, `a tale` 1); non-ASCII left: 1 title (`ǐ`), 2 names (Cyrillic). Blocking: 61,426 candidate pairs out of 38,883,586 (75,649 × 514), reduction ratio 0.998420; 28,947 books and 507 works with a candidate; 359 shared blocks, largest `S300` 328 × 8 = 2,624, `H400` 368 × 6 = 2,208, `W420` 419 × 5 = 2,095; 7 works without a candidate (the 3 of the 1% sample, `Lappiske eventyr og sagn`, `The chronicles of the Bastile ..`, `A Case Of Sardines`, and `Nightmare tales` by `Елена Петровна Блаватская`, in Cyrillic) | blocking cell about 26 s | Development workspace. |
| 2026-12-17 | `nb_silver_linking`, similarity, veto and score cells | the 61,426 pairs above | Title similarity: 0.0 8,115; 0.1 32,345; 0.2 17,296; 0.3 2,890; 0.4 375; 0.5 133; 0.6 65; 0.7 13; 0.8 5; 0.9 2; 1.0 187. Author: 0.0 563; 0.1 5,893; 0.2 15,362; 0.3 13,578; 0.4 8,613; 0.5 5,527; 0.6 1,881; 0.7 290; 0.8 271; 0.9 7; 1.0 9,441. At 0.9: title and author 169, title only 20, author only 9,279, neither 51,958. Best title of each of the 507 works: 1.0 175, 0.9 1, 0.8 1, 0.7 5, 0.6 13, 0.5 27, lower 285. Years, pairs with title >= 0.9: birth 180 / 3 of 183, death 177 / 1 of 178; all pairs: birth 10,848 / 35,302, death 10,821 / 31,589. Veto: 34,891 of 61,426 vetoed, 0 with title >= 0.9, 35 with only the author >= 0.9. The 20 pairs with title >= 0.9 and author < 0.9, read by hand: all the same work (author 0.43 to 0.80: initials, `lady morgan` and `sydney morgan`, full middle names; "The Missionary" matches three Gutenberg volumes). Score of the 26,535 pairs not vetoed: 0.8 8; 0.85 15; 0.9 12; 0.95 1; 1.0 166 (lower buckets in the log). Lowest scores with title >= 0.9: "Darkness and dawn" 0.830 (author `f w farrar`, 0.43), "The Thunder Bird" 0.850, "The Scarlet Pimpernel" 0.858. Highest scores with title < 0.9, read by hand: "Le roman d'un jeune homme pauvre" and "… (Play)" 0.903 (a play from the novel, another work), "… (Novel)" 0.886 (same work), "The boys of Columbia High on the ice" and "… on the diamond" 0.883 (another book of the series), "Children of the Ghetto" and "The Grandchildren of the Ghetto" 0.870 (another work), "… on the gridiron" 0.868, "More kindred of the wild" and "The Kindred of the Wild" 0.854 (another work), "Mansfield Park [1/3]" and "Mansfield Park" 0.844 (same work), "Tom Swift and His Photo Telephone" and "… Giant Telescope" 0.830, "Paul the Peddler" and "Phil, the Fiddler" 0.825, "… in track athletics" 0.807 (all other works) | cells about 12 s, 1 s and 1 s | Development workspace. With 514 works the gap of the 1% sample is gone: true matches with a weak author (0.830 to 0.894) and other books of the same author or series (0.807 to 0.903) overlap. Without the revision of D55, the 3 birth-year disagreements among the pairs with title >= 0.9 would have been vetoed. |
| 2026-12-17 | `nb_silver_linking`, match cell (D54: title >= 0.90, score >= 0.80, not vetoed) | the 61,426 pairs of the 5% sample | 189 matches linking 176 of 514 works and 189 books. Works with several books: 10 ("The missionary" 3 volumes; "The attaché, or, Sam Slick in England" 3 volumes; "The Alhambra" 3; "Jess, a novel" 2, one of them the French "Jess: Épisode de la guerre du Transvaal"; "John Inglesant, a romance" 2 volumes; "The Return of the Native" 2; "The boys of Columbia High on the ice" 2, ebooks 74588 and 75067, titles not shown by the log). Books with several works: 0. Pairs that reach the title minimum but not the score: 0. Pairs that reach the score but not the title minimum: 13, the same pairs read by hand above plus three at 0.800 ("Patty's Suitors" and "Patty's Success", "The inevitable" and "The Law Inevitable", "Dotty Dimple's Flyaway" and "… at Play", other works); among the 13 only "Le roman d'un jeune homme pauvre (Novel)" and "Mansfield Park [1/3]" are the same work | not recorded | Development workspace. On this sample the score threshold excludes no pair with title >= 0.9: the title minimum does all the work. The log of the works with several books showed one Gutenberg title per work, so the two Columbia High books could not be checked: the log was changed to list every book with its title. Rerun with the new log, same counts: ebook 74588 is "The boys of Columbia High on the ice" (the same work) and ebook 75067 "The boys of Columbia High on the river", another book of the series, a false match: `ice` and `river` differ by 3 edits in a title of 34 characters, title similarity 0.91. The other 9 works with several books are volumes ("The missionary" I to III, "The attaché" Volume 01, 02 and Complete, "John Inglesant" 1 and 2 of 2), duplicate Gutenberg books ("The Alhambra" 3, corrected on 2026-12-18: two in English and one Finnish translation, ebook 38192; "The flaming jewel", "The mansion", "The Return of the Native", "The Pursuit of the House-Boat" 2 each) and one translation ("Jess" and the French "Jess: Épisode de la guerre du Transvaal"). |
| 2026-12-17 | `nb_silver_linking`, best-title cell (D58) | the 189 matches of D54 on the 5% sample | 188 of 189 matches kept, linking 176 works and 188 books. 1 dropped: "The boys of Columbia High on the ice" and ebook 75067 "… on the river" (title 0.91, best title of the work 1.0). Works with several books after D58: 9 (volumes, duplicate Gutenberg books, the translation of "Jess"); books with several works: 0 | not recorded | Development workspace. The rule removed exactly the false match found in step 6.3 and no true match. |
| 2026-12-17 | `nb_silver_linking`, load cell (D59), first version with `saveAsTable` and `mode("overwrite")` | the 188 matches kept by D58 on the 5% sample | `dbo.work_book_links` created: operation `CREATE OR REPLACE TABLE AS SELECT`, version 0, 188 rows, rule `title>=0.90;score>=0.80;title_weight=0.70;year_veto=1;best_title` | not recorded | Development workspace. The operation shows that `saveAsTable` with overwrite replaces the table and its schema: the write was changed to `writeTo(...).overwrite`, which keeps the schema (D59). Corrected in the review of phase 8: without `overwriteSchema` the schema is not replaced (section Review of phase 8). |
| 2026-12-17 | `nb_silver_linking`, load cell (D59), rerun with `writeTo(...).overwrite` | same input | Operation `WRITE`, version 1, 188 rows; compared with version 0 (188 rows): 0 pairs added, 0 removed, 0 with a changed score or rule | not recorded | Development workspace. Idempotent: same rows, but a new Delta version at every run, as expected for an overwrite. |

### Precision (step 6.6, D60, D61)

Sample drawn by `nb_test_linking` (seed 42) from the 188 matches of `dbo.work_book_links`, development workspace, Open Library 5% sample, 2026-12-18. The verdicts were proposed by Claude from the titles, authors, years and language in the log, and confirmed by the owner; the texts of the books were not opened.

| Stratum | Matches | Read | Right | Precision |
|---|---|---|---|---|
| Score below 1 | 22 | 22 (all) | 22 | 100% |
| Score 1 | 166 | 50 (random) | 50 | 100% |
| **Weighted total** | **188** | **72** | **72** | **100%, at least about 95.7% with 95% confidence** |

- The lower bound comes from the hypergeometric distribution: with no error in 50 pairs drawn from 166, at most 8 of the 116 unread pairs can be wrong at 95% confidence, so (188 - 8) / 188. To be quoted as "no error in 72 matches read, precision of at least about 95%", not as 100%.
- One right pair is a translation: "The Alhambra" and the Finnish ebook 38192 (D61). Counted as an error, it would give a weighted precision of 98.2%, at least about 93.1%.
- Other right pairs worth noting: separate volumes ("The missionary" I to III, "The attaché" Volume 01, 02 and Complete), two English ebooks of one work ("The flaming jewel", "The Alhambra"), two spellings ("No defence" and "No Defense, Complete"), a birth year that differs by one (Frances Trollope, 1779 and 1780), an author without years in Open Library ("The Cabin on the Prairie", Charles H. Pearson, the least documented pair).

### Recall (step 6.7, D61, D62)

Works without a match drawn by `nb_test_linking` (seed 42), development workspace, Open Library 5% sample, 2026-12-18: 514 works, 176 linked, 338 without a match. The verdicts were proposed by Claude from the titles, authors and years in the log, and confirmed by the owner; the texts of the books were not opened. Before it, `nb_silver_linking` was rerun after the move of the normalisation functions to `nb_silver_common`: version 2, 188 rows, 0 pairs added, removed or changed.

| Group (best title among the candidates) | Works | Read | Missed matches | Estimate for the group |
|---|---|---|---|---|
| 0.5 or more | 46 | 46 (all) | 15 | 15 |
| No candidate | 7 | 7 (all) | 1 | 1 |
| Below 0.5 | 285 | 50 (random) | 6 | 34.2 |
| **Total** | **338** | **103** | **22** | **50.2** |

**Recall = 176 / (176 + 50.2) = 77.8%, between about 68% and 85% with 95% confidence** (hypergeometric interval of the third group: 15 to 66 missed works out of 285). Share of the works available on Gutenberg (Q4): 176 / 514 = 34.2% as linked, about 44% with the estimated missed works.

| Cause of the miss | Works | In the sample | Estimated weight |
|---|---|---|---|
| Volume or text in brackets in the title | "The cruise of the Midge", "The cavaliers of Virginia", "Helon's pilgrimage to Jerusalem", "Madame Sans-Gêne", "Commerce of the prairies" (part 2), "Mansfield Park [1/3]", "Le roman d'un jeune homme pauvre" (`(Novel)`), "Filipinas dentro de cien años" | 8 | 8 |
| Longer title on one side, with no separator known to the rules | "The Triumph of the Egg", "A guest at the Ludlow", "The merry men & other tales", "Tom Swift and His Photo Telephone", "Feats on the fiord", "Tales about birds" | 6 | 15.4 |
| Author under another name | "Tomaso's fortune" (Merriman, pseudonym of Scott), "The young mountaineers" (Craddock, pseudonym of Murfree), "A man of two countries" (Harriman, married name Browne), "Nightmare tales" (Blavatsky, in Cyrillic) | 4 | 13.4 |
| Author with a role in Gutenberg, excluded by D50 | "Modern Short Stories" (contributors, editor), "The young circus rider" (adapter), "Child life in prose" (editor) | 3 | 7.7 |
| Different title | "Uncle Remus and his legends of the old plantation" | 1 | 5.7 |

- The weight counts 5.7 works (285 / 50) for each miss of the third group, 1 for the others.
- Verdicts with less evidence: "Uncle Remus and his legends of the old plantation" is taken as the British title of "Uncle Remus, His Songs and His Sayings" from general knowledge, not from the data (without it, about 80%); "The merry men & other tales" (1924) as the collection of ebook 344, tables of contents not compared.
- Three doubtful works counted as not missed: "Works (Ethan Frome / Hermit and the Wild Woman and other stories)", in two separate ebooks; "Tales of fairyland" by Fergus Hume, maybe a reissue of "The chronicles of Fairy land"; "William Shakespeare" (1898), content unknown. Counted as missed, the recall would be about 77%.
- A change of the rules based on these works must be measured on a new sample (another seed): on this one the recall would be too optimistic.

### Precision and recall after the title rules of D63

Development workspace, Open Library 5% sample, 2026-12-18. These are the final numbers of phase 6; the two sections above measure the rules before D63. The verdicts were proposed by Claude and confirmed by the owner, as before.

| Measure | Before D63 | After D63 |
|---|---|---|
| Matches in `dbo.work_book_links` | 188 | 206 (version 3: 18 pairs added, 0 removed, 0 changed) |
| Works linked, of 514 | 176 (34.2%) | 186 (36.2%) |
| Precision, lower bound at 95% | about 95.7% | about 96.1% |
| Recall, same evidence (91 works of the third group) | 78.5% | **83.0%, between about 77% and 88%** |

**Precision.** The 18 added pairs were all read and are right: 11 works, of which 10 had no match before ("No defence" only gains its three volumes). With the 72 pairs of step 6.6, 90 of the 206 matches are read with no error; the unread ones are still 116, with at most 8 wrong: (206 - 8) / 206. "The merry men & other tales" is the added pair with less evidence.

**Recall.** 328 works without a match, drawn again by `nb_test_linking` with seed 43:

| Group | Works | Missed matches |
|---|---|---|
| 0.5 or more | 37 (all read) | 5: "Commerce of the prairies", "Filipinas dentro de cien años", "Modern Short Stories", "The young circus rider", "Tom Swift and His Photo Telephone" |
| No candidate | 7 (all read) | 1: "Nightmare tales" |
| Below 0.5 | 284 | 1 known, "Tomaso's fortune" (moved here from the first group), and 31.1 estimated on the other 283 |

- The third group is estimated on the two samples together: 91 different works (9 are in both), 10 missed, 283 * 10 / 91 = 31.1. The first sample can be used again because the rules of D63 recovered none of its works in this group. Missed works: 5 + 1 + 1 + 31.1 = 38.1; recall = 186 / (186 + 38.1). On the new sample alone: 5 missed of 50, recall 84.0%, between about 74% and 91%.
- The 5 missed works of the new sample: "Der Aufruhr in den Cevennen" (English translation, ebooks 31738 and 31739), "Child life in prose" (Whittier is the editor; also in the first sample), "But gentlemen marry brunettes" (Finnish translation, ebook 73459), "The days of auld lang syne" (Ian Maclaren, pseudonym of John Watson), "The Mayflower" by Harriet Beecher Stowe (ebook 31390, "The May Flower, and Miscellaneous Writings").
- **The gain of the rules is about 4.5 points** (78.5% to 83.0%), not the difference from the 77.8% of the first measure, which comes from a smaller sample.
- **The true recall can be lower.** "The Mayflower" was not among the books shown by the notebook: it was remembered and then found on the web, so other misses can be hidden in the same way.
- Doubtful, counted as not missed: "Can such things be?", by William Gleeson in Open Library and by Ambrose Bierce in Gutenberg; taken as two works.
- Share of the works available on Gutenberg (Q4): 36.2% as linked, about 44% with the estimated missed works.

**Rerun after the code review** (2026-12-18, development workspace, same data): `dbo.work_book_links` version 4, operation `WRITE`, 206 rows; compared with version 3, 0 pairs added, 0 removed, 0 with a changed score or rule. The fixes of the review change no match on the 5% sample, so the precision and recall above still hold.

### First run in the main workspace

Workspace `literary-data-platform-prod`, 2026-12-18, deployed from `main` after the merge of phase 6, Open Library snapshot 2026-11-30, 5% sample. Every count is the same as in the development workspace.

| Notebook | Result | Time (UTC) |
|---|---|---|
| `nb_silver_openlibrary` | `ol_works` 514 rows (403 inserted), `ol_authors` 475 (360 inserted), `ol_work_authors` 565 (444 inserted), 0 updated and 0 deleted in all three; `ol_ratings` 194 and `ol_reading_log` 2,474 rows written | load cell from 10:33:45 to 10:34:23 |
| `nb_silver_linking` | `work_book_links` created, 206 rows (`WRITE` version 1) | from 10:38:39 (first log line) to 10:41:50, about 3 min 11 s |

## Analytical model (phase 7)

### Profile of silver before gold (step 7.1)

Development workspace, 2026-12-18, Open Library snapshot 2026-11-30, 5% sample. T-SQL query in `wh_gold` on `lh_silver` with three-part names.

| Table | Rows | Findings |
|---|---|---|
| `ol_works` | 514 | 514 distinct keys; key up to 18 bytes, title up to 216 bytes; no null title or year; years from 1800 to 1930; every work has an author; 186 on Gutenberg |
| `ol_authors` | 475 | 475 distinct keys; key up to 20 bytes, name up to 48 bytes; no null name; 103 without a birth year |
| `ol_work_authors` | 565 | No pair without its author |
| `ol_ratings` | 194 | No rating without its work; dates from 2018-08-09 to 2026-11-26 |
| `ol_reading_log` | 2,474 | No entry without its work; dates from 2017-12-30 to 2026-11-30; `Want to Read` 2,056, `Already Read` 308, `Currently Reading` 110, no `Stopped Reading` |

### Dimensions (step 7.2)

Development workspace, 2026-12-18, same snapshot and sample. The three procedures were run twice in a row in `wh_gold`.

| Table | Rows | Rerun |
|---|---|---|
| `dim_work` | 514, of which 186 on Gutenberg | Same sum of the surrogate keys |
| `dim_author` | 475 | Same sum of the surrogate keys |
| `dim_date` | 3,652, from 2017-01-01 to 2026-12-31 | Same number of rows |

The "Unknown" rows were added later, in step 7.4.

### "Unknown" rows and repair by the MERGE (step 7.4)

Development workspace, 2026-12-18. `usp_insert_unknown_rows` was run twice; then one title was set to null and a work not in silver was added by hand, and the loads of `dim_work` and `dim_author` were run again.

| Check | Result |
|---|---|
| Rows | `dim_work` 515, `dim_author` 476: silver plus one "Unknown" row each |
| "Unknown" rows after two runs and the MERGE | 1 in each dimension |
| Added work not in silver | Deleted by the MERGE (D67) |
| Title set to null | Restored, with the same surrogate key |
| Distinct surrogate keys of `dim_work` | 515, none repeated |

### Facts, bridge and transaction (step 7.5)

Development workspace, 2026-12-18, same snapshot and sample. `usp_load_gold` was run twice in a row.

| Table | Rows after two loads | Check |
|---|---|---|
| `fact_rating` | 194 | As in silver |
| `fact_reading_log` | 2,474 | As in silver |
| `bridge_work_author` | 566, on 515 works | The 565 pairs of silver and the "Unknown" one |

No event on the "Unknown" work, none with a work or date key missing from the dimensions.

**Load that fails halfway.** The last procedure was replaced by one that empties `fact_reading_log` and raises an error, and one title was set to null before the load. After the failure the error reached the caller, `fact_reading_log` still had 2,474 rows, the title was still null (the repair done by the MERGE was rolled back too) and no transaction was open. A new deployment put the procedure of the repository back, and the next load gave 2,474 rows and no null title.

### Double counting through the bridge (step 7.6)

Development workspace, 2026-12-18, same snapshot and sample. `Already Read` entries; 20 works have more than one author.

| Count | Right | With a join to the bridge | Counted twice or more |
|---|---|---|---|
| All the entries | 308 | 332 | 24 (7.8%) |
| Entries of works with an author born before 1850 | 106, with `EXISTS` | 112 | 6 (5.7%) |

### Answers to Q1-Q4 in SQL (step 7.7)

**Replaced by the answers after D70**, in the next section: these are kept because they show the effect of the wrong years.

Development workspace, 2026-12-18, snapshot 2026-11-30, 5% sample, views of D69. The totals of the views match the fact tables: 308 "Already Read" entries (332 when the rows by author are added up, as in step 7.6), 194 ratings, 514 works, 186 on Gutenberg. These are numbers of a small sample, not results of the project: they are measured again on the full subset in phase 11.

**Q1, most read.** Works: The Last Unicorn 46, The Scarlet Pimpernel 43, The Enchanted April 18, Lilith 14, The Return of the Native 14. Authors: Peter S. Beagle 46, Emma Orczy 43, Elizabeth von Arnim 18, George MacDonald 17, Thomas Hardy 14.

**Q2 and Q4, by decade of first publication.**

| Decade | Ratings | Rated works | Average rating | Works | On Gutenberg | Share |
|---|---|---|---|---|---|---|
| 1800 | 8 | 3 | 4.00 | 9 | 4 | 44.4% |
| 1810 | 12 | 1 | 3.00 | 4 | 3 | 75.0% |
| 1820 | 1 | 1 | 5.00 | 6 | 2 | 33.3% |
| 1830 | 8 | 1 | 4.13 | 16 | 5 | 31.3% |
| 1840 | 1 | 1 | 1.00 | 11 | 4 | 36.4% |
| 1850 | 1 | 1 | 2.00 | 18 | 4 | 22.2% |
| 1860 | 5 | 3 | 4.40 | 18 | 6 | 33.3% |
| 1870 | 4 | 2 | 3.75 | 29 | 14 | 48.3% |
| 1880 | 7 | 5 | 4.29 | 39 | 15 | 38.5% |
| 1890 | 28 | 12 | 3.36 | 89 | 35 | 39.3% |
| 1900 | 72 | 9 | 4.22 | 100 | 43 | 43.0% |
| 1910 | 13 | 10 | 4.08 | 75 | 30 | 40.0% |
| 1920 | 34 | 11 | 3.68 | 87 | 21 | 24.1% |
| 1930 (one year) | 0 | 0 | - | 13 | 0 | 0.0% |

**Q3, reads by availability.**

| On Gutenberg | Works | Works read at least once | Entries | Average per work | Median per work |
|---|---|---|---|---|---|
| No | 328 | 26 (7.9%) | 105 | 0.32 | 0 |
| Yes | 186 | 59 (31.7%) | 203 | 1.09 | 0 |

The median is 0 in both groups because most works have no entry, so it does not tell them apart; the share of works read at least once does.

**Wrong years in the source.** The most read work, The Last Unicorn, has 1900 as its year, and The Music of Dolphins has 1920: both are books of the second half of the 20th century, so they are outside the scope and enter the subset only because of a wrong `first_publish_date` in Open Library. Together they are 58 of the 308 entries (18.8%). 

**Works published before the birth of their oldest known author** (2026-12-18, query on gold): 8 of 514 works, with 64 of the 308 entries (20.8%). Left out of the subset by D70.

| Work | Year in the source | Birth of the author | On Gutenberg | Entries |
|---|---|---|---|---|
| The Last Unicorn | 1900 | 1939 | no | 46 |
| The Music of Dolphins | 1920 | 1952 | no | 12 |
| Saved at sea | 1800 | 1849 | yes | 4 |
| Jess, a novel | 1800 | 1856 | yes | 2 |
| Chagyu ya allyamanŭn | 1900 | 1920 | no | 0 |
| Le tabouret d'or | 1900 | 1939 | no | 0 |
| Strive and succeed | 1800 | 1832 | yes | 0 |
| Sämmtliche Märchen | 1800 | 1805 | no | 0 |

### After the impossible years are left out (D70)

Development workspace, 2026-12-18, same snapshot and sample. `nb_silver_openlibrary`, `nb_silver_linking`, then `usp_load_gold`.

| Table or count | Before | After |
|---|---|---|
| `ol_works` | 514 | 506 (8 deleted, 0 inserted or updated) |
| `ol_authors` | 475 | 469 (6 deleted) |
| `ol_work_authors` | 565 | 557 (8 deleted) |
| `ol_ratings`, `fact_rating` | 194 | 154 |
| `ol_reading_log`, `fact_reading_log` | 2,474 | 2,059 |
| `work_book_links` | 206 | 202 (4 removed, 0 added or changed) |
| `dim_work`, with the "Unknown" row | 515 | 507 |
| `dim_author`, with the "Unknown" row | 476 | 470 |
| `bridge_work_author` | 566 | 558 |
| Works on Gutenberg | 186 (36.2%) | 183 (36.2%) |
| "Already Read" entries | 308 | 244 |
| Events on the "Unknown" work | 0 | 0 |

The 8 works are those of the table in step 7.7. Q3 with the new data:

| On Gutenberg | Works | Works read at least once | Entries | Average per work | Median per work |
|---|---|---|---|---|---|
| No | 323 | 24 (7.4%) | 47 | 0.15 | 0 |
| Yes | 183 | 57 (31.1%) | 197 | 1.08 | 0 |

**Rerun after the code review** (2026-12-18, same workspace and data): a work with an author entry without a key is no longer left out. The 8 works had none, so the counts are the same: 506 works, 202 pairs, with 0 added, removed or changed. The answers below are from this run, and their totals match the tables above.

**Q1, most read.** Works: The Scarlet Pimpernel 43, The Enchanted April 18, Lilith 14, The Return of the Native 14, Headlong Hall 9. Authors: Emma Orczy 43, Elizabeth von Arnim 18, George MacDonald 17, Thomas Hardy 14, Thomas Love Peacock 10.

**Q2 and Q4, by decade of first publication.**

| Decade | Ratings | Rated works | Average rating | Works | On Gutenberg | Share |
|---|---|---|---|---|---|---|
| 1800 | 2 | 1 | 3.50 | 5 | 1 | 20.0% |
| 1810 | 12 | 1 | 3.00 | 4 | 3 | 75.0% |
| 1820 | 1 | 1 | 5.00 | 6 | 2 | 33.3% |
| 1830 | 8 | 1 | 4.13 | 16 | 5 | 31.3% |
| 1840 | 1 | 1 | 1.00 | 11 | 4 | 36.4% |
| 1850 | 1 | 1 | 2.00 | 18 | 4 | 22.2% |
| 1860 | 5 | 3 | 4.40 | 18 | 6 | 33.3% |
| 1870 | 4 | 2 | 3.75 | 29 | 14 | 48.3% |
| 1880 | 7 | 5 | 4.29 | 39 | 15 | 38.5% |
| 1890 | 28 | 12 | 3.36 | 89 | 35 | 39.3% |
| 1900 | 43 | 8 | 4.16 | 97 | 43 | 44.3% |
| 1910 | 13 | 10 | 4.08 | 75 | 30 | 40.0% |
| 1920 | 29 | 10 | 3.59 | 86 | 21 | 24.4% |
| 1930 (one year) | 0 | 0 | - | 13 | 0 | 0.0% |

**Q4, authors with the most works:** Robert W. Chambers 5 of 5 on Gutenberg, G. A. Henty 4 of 5, George MacDonald 5 of 5, Oliver Optic 3 of 4, Charles Dickens 1 of 4.

The precision and recall of phase 6 were measured before D70 and not measured again.

### First load of gold in the main workspace

Workspace `literary-data-platform-prod`, 2026-12-18, deployed from `main` after the merge of phase 7, Open Library snapshot 2026-11-30, 5% sample. Every count is the same as in the development workspace.

| Table | Rows | Distinct surrogate keys |
|---|---|---|
| `dim_work` | 507 | 507 |
| `dim_author` | 470 | 470 |
| `dim_date` | 3,652 | 3,652 |
| `bridge_work_author` | 558 | - |
| `fact_rating` | 154 | - |
| `fact_reading_log` | 2,059 | - |

It was the first load into empty dimensions, with the "Unknown" row (-1) inserted before every other: the generated keys are all distinct. Before it, `nb_silver_linking` wrote 202 pairs: 4 removed with the works of D70, 0 added or changed.

## Data quality (phase 8)

### Keys and rows without a dimension (step 8.2)

`nb_quality_silver`, development workspace, 2026-12-18, silver with the Open Library 5% sample.

| Run | Checks | Passed | Failed | In error | Outcome |
|---|---|---|---|---|---|
| The checks of the notebook | 15 | 15 | 0 | 0 | Gold can be loaded |
| The same, with 4 trial entries in a temporary cell | 19 | 15 | 3 | 1 | Stopped with an error, after the 19 results were saved |

The trial entries read a temporary view with the keys `a`, `a`, `b` and null, not the tables of silver. Each one gave the expected result:

| Trial check | Severity | Status | Wrong rows | Stops the run |
|---|---|---|---|---|
| Key not null | blocking | failed | 1 | Yes |
| Key unique | blocking | failed | 1 | Yes |
| Key in `dbo.ol_works` | warning | failed | 4 | No |
| Query on a missing table | warning | error | - | Yes |

The rows of the trial run stay in `quality.check_results` of the development workspace (`run_id` starting with `eaef01f7`).

### Profile of the values before the rules (step 8.3)

Development workspace, 2026-12-18, silver with the Open Library 5% sample.

| Table | Rows | Birth years | Death years | Death before birth | Life under 15 years | Life from 101 to 120 | Life over 120 |
|---|---|---|---|---|---|---|---|
| `ol_authors` | 469 | 1485 to 1960 | 1561 to 2000 | 0 | 0 | 0 | 0 |
| `pg_book_authors` | 109,121 | -1811 to 1981 | -1751 to 2025 | 0 | 1 (Alan L. Strang, 1908-1919) | 85 (the longest is Ramanuja, 1017-1137) | 0 |

`pg_books.language` is never null: every value is made of codes of 2 or 3 lower case letters, separated by `; ` when there are several. English alone is 61,977 books, then French 4,207, Finnish 3,696, German 2,416.

### Plausible values (step 8.3)

`nb_quality_silver`, development workspace, 2026-12-18, same data: 22 checks, 21 passed, 1 failed as a warning, 0 in error, so gold can be loaded. The checks and the write of the log took about 46 seconds.

The warning is `ol_work_authors_born_before_work`, 2 pairs, with opposite causes:

| Work | Year | Author | Born | What looks wrong |
|---|---|---|---|---|
| Israel Rank (`/works/OL204476W`) | 1907 | Simon Heffer | 1960 | The author: probably the writer of an introduction to a later edition |
| Sketches by Boz (`/works/OL8721464W`) | 1800 | Charles Dickens | 1812 | The year, earlier than the birth of its author |

The check finds that two values contradict each other, not which one is wrong: a rule that left out these works would also lose Israel Rank.

### Rows and freshness (step 8.4)

`nb_quality_silver`, development workspace, 2026-12-18, same data, three runs in a row of 40 results each. The second and the third ran with a temporary cell that pretended other counts in the last good run and a limit of 10 days for Open Library; no table was changed.

| Run | `accept_row_changes` | Passed | Failed | Last good run found | Outcome |
|---|---|---|---|---|---|
| 1, `562ebe86` | False | 39 | 1 | none | Gold can be loaded |
| 2, `464a698a`, pretended counts | False | 36 | 4 | 1 | Stopped by `ol_works_row_change` |
| 3, `8da766e2`, pretended counts | True | 36 | 4 | 1, not the blocked 2 | Gold can be loaded |

Pretended changes: `ol_works` 506 rows against 5,000 (-89.9%), blocking in run 2 and a warning in run 3; `ol_ratings` 154 against 130 (+18.5%), a warning. Open Library 18 days old, a warning with the limit of 10.

Rows saved in `quality.row_counts`, the first reference:

| Table | Rows |
|---|---|
| `ol_works` | 506 |
| `ol_authors` | 469 |
| `ol_work_authors` | 557 |
| `ol_ratings` | 154 |
| `ol_reading_log` | 2,059 |
| `pg_books` | 78,518 |
| `pg_book_authors` | 109,121 |
| `work_book_links` | 202 |

Age of the snapshots: Open Library 18 days (2026-11-30), Gutenberg 40 days (2026-11-08). The first run took about 62 seconds, in a session just started.

### Gate before gold (step 8.6)

`pl_load_gold` (D79), development workspace, 2026-12-21, after a `fab deploy` from the feature branch with the ID rules of the pipeline in `deploy/parameter.yml`.

| Run | `quality_silver` (notebook) | `load_gold` (stored procedure) |
|---|---|---|
| Normal | Succeeded | Succeeded |
| With a temporary last cell that raises an error | Failed | Not run |

The temporary cell, added in the Fabric interface, is not in the repository: a new deployment removes it. Durations not recorded.

### Empty source in the gold procedures (phase 8)

Development workspace, 2026-12-21. `lh_silver.dbo.ol_reading_log` emptied with `DELETE` (Delta version 12) and restored with `RESTORE TABLE ... TO VERSION AS OF 11` (2,059 rows). Before the test, the title of one row of `dim_work` was set to `ROLLBACK TEST` by hand: a committed load would have set it back to the title of silver.

| Step | Result |
|---|---|
| Gold before the test | `dim_work` 507, `dim_author` 470, `bridge_work_author` 558, `fact_rating` 154, `fact_reading_log` 2,059; marker 1 |
| `EXEC dbo.usp_load_gold` with `ol_reading_log` empty (SQL analytics endpoint read 0 rows) | Error 50007, `lh_silver.dbo.ol_reading_log is empty: fact_reading_log was not changed.`, after about 4 seconds |
| Gold after the error | Same counts, marker 1: the MERGE of `dim_work`, run before the error, was rolled back (D67) |
| `EXEC dbo.usp_load_gold` after the restore | No error; same counts, marker 0 |

Only 50007 was tried: 50001 to 50006 use the same `IF NOT EXISTS ... THROW` pattern and were checked by reading the code.

### Review of phase 8

Development workspace, 2026-12-21, after a `fab deploy` of the fixes of the review (commit `6411526`).

| Run | Result |
|---|---|
| `nb_test_normalize` | All 22 title cases and 13 name cases passed |
| `pl_load_gold` | Both activities succeeded. 44 results: 29 blocking passed, 14 warnings passed, 1 warning failed (the 2 pairs whose author is born after the work). The 4 new reference checks passed |
| Overwrite of an existing Delta table with `saveAsTable`, `mode("overwrite")`, no `overwriteSchema`, in a schema `test` then dropped | Type changed from `INT` to `STRING`: failed, `DELTA_FAILED_TO_MERGE_FIELDS`. Extra column: failed, `DELTA_METADATA_MISMATCH`. In both cases the history kept only version 0 (`CREATE OR REPLACE TABLE AS SELECT`): no version written |

The experiment settles the contradiction between the code of `nb_silver_openlibrary` and D59: the code is right, D59 is corrected.

### First run of the checks in the main workspace

`pl_load_gold`, main workspace `literary-data-platform-prod`, 2026-12-21, after the merge of the pull request of phase 8 and a `fab deploy` from `main`. The exported pipeline points to the notebook `nb_quality_silver`, the Warehouse `wh_gold`, its SQL endpoint and the workspace of the main workspace: the four rules of `deploy/parameter.yml` worked.

| Activity | Status | Duration |
|---|---|---|
| `quality_silver` (notebook) | Succeeded | 1 min 37 s (1 min 34 s in the notebook) |
| `load_gold` (stored procedure) | Succeeded | 15 s |

44 results: 43 passed, 1 warning failed (`ol_work_authors_born_before_work`, 2 rows), the same as in the development workspace. Every row change passed with "nothing to compare with", because this was the first run of the checks there; its counts (506 works, 469 authors, 557 pairs, 154 ratings, 2,059 reading log entries, 78,518 books, 109,121 book authors, 202 links) are now the reference. Snapshots: Open Library 2026-11-30 (21 days), Gutenberg 2026-11-08 (43 days).

`nb_test_normalize` in the main workspace, the same day: all 22 title cases and 13 name cases passed, with the same outputs as in the development workspace.

## Orchestration (phase 9)

### First run of `pl_load_all` (step 9.1)

Development workspace, 2026-12-21, same snapshots and 5% sample as phase 8. Parent pipeline built in the interface (D80 to D83), all activities with the default policy (no retry, timeout 12 hours). Start times as shown in the Output tab of the pipeline, in Italian time (UTC+1: the activity output of `silver_openlibrary` gives `runStartTime` 12:18:30 UTC); durations include the start of each Spark session (D82).

| Activity | Notebook or pipeline | Start | Duration | Result |
|---|---|---|---|---|
| `bronze_openlibrary` | `nb_bronze_openlibrary` | 13:08:41 | 1 min 10 s | Succeeded |
| `bronze_gutenberg` | `nb_bronze_gutenberg` | 13:08:41 | 25 s | Succeeded |
| `silver_gutenberg` | `nb_silver_gutenberg` | 13:09:06 | 1 min 3 s | Succeeded |
| `staging_openlibrary` | `nb_staging_openlibrary` | 13:09:51 | 8 min 36 s | Succeeded |
| `silver_openlibrary` | `nb_silver_openlibrary` | 13:18:27 | 4 min 20 s | Succeeded |
| `silver_linking` | `nb_silver_linking` | 13:22:48 | 7 min 7 s | Succeeded |
| `load_gold` | `pl_load_gold` (legacy Invoke pipeline, wait on completion) | 13:29:56 | 1 min 59 s | Succeeded |

- The whole run took about 23 min 14 s (13:08:41 to 13:31:55). The critical path is the Open Library branch: bronze → staging → silver → linking → gold. The Gutenberg branch ended at about 13:10:09 and waited about 12.5 minutes for it.
- Each activity started about one second after the end of the one before it: the wait between activities is negligible next to the notebooks.
- `staging_openlibrary` is the longest activity: it rewrites the staging tables at every run, even when the bronze snapshot has not changed (D33).
- `silver_linking` took 7 min 7 s as an activity, against about 3 min 11 s from the first to the last log line in the main workspace on 2026-12-18 (section "First run in the main workspace" of phase 6), which leaves out the start of the session: not explained yet.
- The notebook run inside `silver_openlibrary` lasted 258 s (`executionDuration` of the activity output) out of 4 min 20 s for the activity, and 61 s out of 1 min 3 s for `silver_gutenberg`: the pipeline adds about 2 s per activity. `highConcurrencyModeStatus` is null: no shared session (D82).

Idempotence of the run, read from the `_delta_log` folders of `lh_silver` with `fab ls` (the notebook snapshot did not open from the Output tab):

| Table | Load | Last commit | New version from the run |
|---|---|---|---|
| `dbo.ol_works`, `dbo.ol_authors`, `dbo.ol_work_authors` | MERGE | version 3, 2026-12-18 | no |
| `dbo.pg_books` | MERGE | version 2, 2026-12-16 | no |
| `dbo.pg_book_authors` | MERGE | version 0, 2026-12-16 | no |
| `dbo.ol_ratings` | overwrite (D3) | version 13, 12:22 UTC | yes, as expected |
| `dbo.ol_reading_log` | overwrite (D3) | version 15, 12:22 UTC | yes, as expected |
| `dbo.work_book_links` | overwrite (D59) | version 8, 12:29 UTC | yes, as expected |

The MERGE tables got no new version, so the run changed no row in them: rerunning the whole flow on the same snapshots creates no duplicates. The overwritten tables get a new version at every run by design.

### Deployment of `pl_load_all` (step 9.1, D84)

Development workspace, 2026-12-21, `fab deploy` from `feat/phase-9-orchestration`.

| Deployment | Pipeline order in the log | Result |
|---|---|---|
| First, with a rule for the ID of `pl_load_gold` | `pl_load_all` (14:04:15), then `pl_load_gold` (14:04:19): alphabetical | Succeeded, only because `pl_load_gold` already existed |
| Second, with the logical ID of `pl_load_gold` in `referenceName` (D84) | `pl_load_gold` (14:10:22), then `pl_load_all` (14:10:27): dependency order | Succeeded |

After the second deployment, `pl_load_all` exported from the development workspace has `referenceName` = the ID of `pl_load_gold` in that workspace (`536f624d-…`), and the six notebook IDs and the workspace ID of the development workspace: the logical ID and the rules were all replaced.

### Run with no new Open Library dump (step 9.2, D85)

Development workspace, 2026-12-21, `pl_load_all` with the If Condition of D85, `force_openlibrary` = false. Times in Italian time (UTC+1), read from the Output tab.

| Activity | Start | Duration | Result |
|---|---|---|---|
| `bronze_openlibrary` | 14:44:04 | 1 min 15 s | Succeeded, exit value `"false"` (no new file) |
| `bronze_gutenberg` | 14:44:04 | 30 s | Succeeded |
| `silver_gutenberg` | 14:44:34 | 1 min 20 s | Succeeded |
| `new_openlibrary_dump` (If Condition) | 14:45:19 | less than 1 s | Succeeded, False branch (empty): staging and silver of Open Library not run |
| `silver_linking` | 14:45:54 | 4 min 36 s | Succeeded |
| `load_gold` (`pl_load_gold`) | 14:50:30 | 2 min 4 s | Succeeded |

- The whole run took about 8 min 30 s (14:44:04 to 14:52:34), against about 23 min 14 s for the first run of `pl_load_all`, which ran staging and silver of Open Library: about 63% less.
- The critical path is now the Gutenberg branch: `silver_linking` started when `silver_gutenberg` ended (14:45:54), about 35 s after the If Condition.
- `silver_linking` took 4 min 36 s, against 7 min 7 s in the first run, on the same input.

### Run forced with `force_openlibrary` = true (step 9.2, D85)

Development workspace, 2026-12-21, same pipeline, `force_openlibrary` = true. Times in Italian time (UTC+1), read from the Output tab.

| Activity | Start | Duration | Result |
|---|---|---|---|
| `bronze_openlibrary` | 14:56:46 | 1 min 13 s | Succeeded, exit value `"false"` (no new file) |
| `bronze_gutenberg` | 14:56:46 | 28 s | Succeeded |
| `silver_gutenberg` | 14:57:14 | 1 min 4 s | Succeeded |
| `new_openlibrary_dump` (If Condition) | 14:58:00 | 15 min 15 s | Succeeded, True branch run because of the parameter |
| ↳ `staging_openlibrary` | 14:58:00 | 9 min 6 s | Succeeded |
| ↳ `silver_openlibrary` | 15:07:07 | 6 min 7 s | Succeeded |
| `silver_linking` | 15:13:15 | 4 min 21 s | Succeeded |
| `load_gold` (`pl_load_gold`) | 15:17:36 | 2 min 3 s | Succeeded |

- The whole run took about 22 min 53 s (14:56:46 to 15:19:39), close to the 23 min 14 s of the first run: the If Condition adds no measurable time.
- The duration of the If Condition is the sum of its branch.
- `ol_works`, `ol_authors` and `ol_work_authors` still end at version 3 of 2026-12-18 (`fab ls` of `_delta_log`): the forced reload of the same snapshot changed no row.
- `silver_openlibrary` took 6 min 7 s, against 4 min 20 s in the first run, on the same input.

### First run of `nb_refresh_silver_endpoint` (step 9.3, D86)

Development workspace, 2026-12-21, after `fab deploy` from the branch; notebook run by hand, not from the pipeline. Times as logged by the session (UTC).

| Measure | Value |
|---|---|
| Tables in the response | 15 (`dbo` 8, `staging` 5, `quality` 2) |
| Status | `Success` for all 15 |
| Duration of the refresh call | 5.4 s (from the POST to the response) |
| From the first log line to the last | about 6 s (14:43:33 to 14:43:39) |

- The call answered with the result at once: no `Refresh operation` line in the log, so the branch for a long-running operation (HTTP 202) was not exercised in this run.
- The response lists every Delta table of `lh_silver`, also `staging` and `quality`, which gold does not read.
- The context keys `currentWorkspaceId` and `defaultLakehouseId` and semantic link work in a Python notebook.

### Run of `pl_load_all` with the changes of step 9.3 (D86 to D88)

Development workspace, 2026-12-21, after `fab deploy` from the branch, default parameters (`force_openlibrary` = false, `accept_row_changes` = false). Times in UTC, from `runStartTime` and `runEndTime` of the activity outputs (the notebook run, without the queue of the activity); `executionDuration` as given by the output.

| Pipeline | Activity | Notebook start | Notebook end | `executionDuration` | Result |
|---|---|---|---|---|---|
| `pl_load_all` | `bronze_gutenberg` | 14:47:34.9 | 14:47:47.4 | 18 s | Succeeded |
| `pl_load_all` | `bronze_openlibrary` | 14:47:34.8 | 14:49:15.8 | 108 s | Succeeded, exit value `"false"` |
| `pl_load_all` | `silver_gutenberg` | 14:47:54.3 | 14:48:49.5 | 61 s | Succeeded |
| `pl_load_all` | `new_openlibrary_dump` | | | | Succeeded, output `{}`: False branch, Open Library skipped |
| `pl_load_all` | `silver_linking` | 14:49:28.1 | 14:57:28.5 | 484 s | Succeeded |
| `pl_load_gold` | `quality_silver` | 14:57:39.5 | 14:58:57.5 | 92 s | Succeeded |
| `pl_load_gold` | `refresh_silver_endpoint` | 14:59:14.9 | 14:59:41.1 | 31 s | Succeeded |
| `pl_load_gold` | `load_gold` (stored procedure) | | | 11 s | Succeeded |

- The whole run took about 12 min 20 s, from the first notebook start (14:47:34.8) to the end of `refresh_silver_endpoint` plus the 11 s of `load_gold`; the total of the run was not read from the Monitoring hub.
- The output of the legacy Invoke pipeline activity holds only the run ID and the name of the child (`pipelineRunId`, `pipelineName`): the activities of the child were read from its run in the Monitoring hub (D83).
- `refresh_silver_endpoint` took 31 s as a notebook, against 5.4 s for the refresh call alone in the run by hand: most of it is the start of the Python session. It adds about 50 s to the run, with the gap between activities.
- `silver_linking` took 484 s (8 min 4 s), the longest so far on the same input (between 4 min 21 s and 7 min 7 s as activity in the runs of steps 9.1 and 9.2): still within the 30 min timeout of D87, and one more point for the variance to be looked at in phase 11.
- `quality_silver` ran with the expression of D88: its log line `Run e38384757a9b42f9bcd39c9f97a6d1dc, accept_row_changes = False` (14:57:54 UTC) shows the default of `pl_load_all` passed through `pl_load_gold` to the notebook, as a boolean (`nb_quality_silver` refuses any other type).
- The ID of `nb_refresh_silver_endpoint` in the development workspace is `f5be0e9b-6b0e-40e0-86c9-de7943a7ea5a` (from the monitoring URL): the `find_value` of its rule after the next `fab export` of `pl_load_gold`.

### First test of the failure alert (step 9.4, D89)

Development workspace, 2026-12-21. Activator `act_load_all_failure`, source: job events of `pl_load_all`, event type `ItemJobFailed` only; rule with an email action, started. Failure made on purpose with a temporary Fail activity `test_failure` (message `Test of the failure alert`, code 500), added in the interface and not connected to any other activity; not in the repository. A timeout of 30 s or 1 min on `bronze_openlibrary` was refused by the interface: the minimum timeout of an activity is 10 minutes.

| Moment | Time (UTC) | Source |
|---|---|---|
| Start of the run (manual) | 16:12:20 | job event, start time |
| `test_failure` failed | 16:12:29 | Monitoring hub, less than 1 s |
| `ItemJobFailed` emitted | 16:25:24 | Feed live of the Activator |
| Event received by the Activator | 16:25:30 | Feed live of the Activator |
| Email received | about 16:25 | Outlook, minutes only (17:25 Italian time) |

- The event came about 13 minutes after the failure of `test_failure`: the other activities, which do not depend on it, ran to the end, and `ItemJobFailed` is emitted for the run, when it ends.
- From the event to the email: under a minute, within the precision of Outlook.
- The event carries the error message of the run (`Operation on target test_failure failed: Test of the failure alert`), the run ID (`jobInstanceId`), `jobInvokeType` = `Manual`, item name and kind, and the workspace.
- Before the first event, the Feed live was empty and the context columns of the email action could not be chosen.
- In the built-in browser of the Claude app, the identity check of Fabric could only be closed, not completed: reading worked, but saving the rule failed ("impossibile applicare la regola") with HTTP 400 in the console. Saved and started from the user's own browser.

### Deployment of `act_load_all_failure` (step 9.4, D90)

Development workspace, 2026-12-21, `fab deploy` from the branch with `LDP_ALERT_EMAIL` and `LDP_TENANT_ID` set: `Published Reflex 'act_load_all_failure'` (17:39:01 to 17:39:03 local time, about 2 s), deployment completed. Checked on an export of the published item to a temporary folder:

- tenant: a GUID, the tenant of the Fabric URLs (`ctid`); no placeholder and no `$ENV:` text left;
- workspace and pipeline: the IDs of the development workspace and of its `pl_load_all`;
- event type `ItemJobFailed`, one recipient with a real address (not `example.invalid`), subject `pl_load_all failed`, headline `A run of pl_load_all failed`;
- rule settings `shouldRun: true`: the rule runs after the deployment, with no manual start.

The same deployment published `pl_load_all` from the repository: the temporary `test_failure` is no longer in the pipeline (checked in the interface). The alert has not yet been tested again after the deployment, and its capacity use has not been measured.

### Test of the weekly schedule (step 9.5, D91)

Development workspace, 2026-12-22, `python deploy/schedule.py` with the Fabric CLI 1.9.0. Schedule of `pl_load_all`: ID `03160497-ea63-429b-9574-f7ef16ff2958`.

| Command | Result |
|---|---|
| `--env dev --enable --test-minutes 15` | `created` |
| same command again | `updated`, same ID: one schedule, no error |
| `--env dev --enable --test-minutes 6` (at 08:50 UTC) | `updated`, same ID, `times` = `08:56` |
| `--env dev --disable` | `updated`, same ID, `enabled = False`, Weekly, Monday, `03:00`, UTC, start `2026-12-22T09:16:00`, end `2027-02-06T00:00:00` |

Run started by the schedule (`fab job run-list`):

| Invoke type | Status | Start (UTC) | End (UTC) | Duration |
|---|---|---|---|---|
| `Schedule` | Completed | 2026-12-22 08:56:02 | 2026-12-22 09:08:03 | about 12 min 1 s |

- The run started 2 s after the time of the schedule. The runs started by hand show `Manual` in the same column.
- No new Open Library dump: the run skipped Open Library (D85), and its duration is in line with the run of step 9.3 (about 12 min 20 s).
- No run started when the schedule was created or updated: the start time set by the script is always in the future (D91).
- The schedule is left turned off in the development workspace. Not checked yet: whether a `fab deploy` of `pl_load_all` keeps the schedule.

### Fixes of the review of phase 9

Development workspace, 2026-12-22. The first `fab deploy` from the branch, in a terminal without `LDP_ALERT_EMAIL` and `LDP_TENANT_ID`, stopped at the validation of `deploy/parameter.yml` with `Environment variable reference '$ENV:LDP_TENANT_ID' could not be resolved` (and the same for `LDP_ALERT_EMAIL`), before publishing anything (D90 corrected). With both variables set, the deployment succeeded.

Run of `pl_load_gold` after the deployment, default parameters (Notebook activity outputs, times UTC):

| Activity | Start | End | Duration |
|---|---|---|---|
| `quality_silver` | 09:39:22 | 09:40:37 | 78 s |
| `refresh_silver_endpoint` | 09:40:43 | 09:40:57 | 16 s |
| `load_gold` | | | 8 s |

- The refresh synced 15 tables, all `Success`, in 1.8 s (`tables by status: {'Success': 15}`): 6 tables of `dbo` read by gold plus `pg_books`, `pg_book_authors`, `work_book_links`, 5 tables of `staging` and 2 of `quality`. The notebook now fails on an empty list: not triggered.
- `pl_load_gold` still refers to `nb_refresh_silver_endpoint` by its logical ID, so the new rule of `deploy/parameter.yml` replaced nothing yet.
- The deployment kept the schedule of `pl_load_all`: `deploy/schedule.py --env dev --disable` after it said `updated` with the same ID `03160497-ea63-429b-9574-f7ef16ff2958` (start `2026-12-22T09:50:00`, Monday `03:00` UTC, turned off).

### First run of `pl_load_all` in the main workspace

Main workspace, 2026-12-22, after the merge of phase 9 and `fab deploy` from `main`. Run started by hand, default parameters (Notebook activity outputs and logs, times UTC):

| Activity | Start | End | Duration |
|---|---|---|---|
| `bronze_openlibrary` | 09:55:56 | 09:56:21 | 33 s, exit value `false` |
| `bronze_gutenberg` | 09:55:56 | 09:56:09 | 18 s |
| `new_openlibrary_dump` | | | false branch, output `{}` |
| `silver_gutenberg` | 09:56:17 | 09:57:16 | 62 s |
| `silver_linking` | 09:57:22 | 10:05:35 | 514 s |
| `pl_load_gold`: `quality_silver` | 10:06:03 | 10:07:23 | 92 s |
| `pl_load_gold`: `refresh_silver_endpoint` | 10:07:39 | 10:07:56 | 32 s |
| `pl_load_gold`: `load_gold` | | | 10 s |

- Whole run: about 12 minutes, as in the development workspace with no new Open Library dump.
- The notebook IDs in the monitoring links are those of the main workspace, not of the development one: the rules of `deploy/parameter.yml` and the logical ID of `nb_refresh_silver_endpoint` were replaced.
- Checks: `accept_row_changes = False` passed from the parent; 44 results, 43 passed, 1 warning (`ol_work_authors_born_before_work`, 2 rows), 0 in error. Rows equal to the last good run of 2026-12-21: 506 works, 469 authors, 557 work-author pairs, 154 ratings, 2059 reading log rows, 78518 books, 109121 book-author pairs, 202 links, the same as in the development workspace. Open Library snapshot 22 days old (limit 45), Gutenberg 44 days (limit 90).
- Refresh: workspace `literary-data-platform-prod`, 15 tables `Success` in 2.8 s.

### Schedule in the main workspace

`python deploy/schedule.py --env main --enable`, 2026-12-22: schedule `08f2a8a9-57d4-4a76-a6a1-3eabb5e28cf9` created, enabled, Weekly, Monday `03:00` UTC, start `2026-12-22T10:25:00`, end `2027-02-06T00:00:00`. First scheduled run expected on Monday 2026-12-28 at 03:00 UTC.

## Phase 10 - Semantic model and report

### `sm_literary` in the development workspace (step 10.1, D92 to D95)

Built in the web editor on 2026-12-22 (6 tables, 6 relationships, 10 measures), exported with `fab export` and deployed with `fab deploy` from the branch: the model was published after `wh_gold` and moved to the workspace folder `report`. A DAX query in the DAX query view of the deployed model, against the answers of the views recorded after the review of phase 7:

| Measure | DAX | SQL (phase 7) |
| --- | --- | --- |
| `Read entries` | 244 | 244 "Already Read" entries |
| `Works read` | 81 | - |
| `Ratings` | 154 | 154 |
| `Average rating` | 3.77 | - |
| `Works` | 506 | 506 |
| `Share on Gutenberg` | 0.36 | 36.2% (183 of 506) |
| `Average reads per work` | 0.48 | - |
| `Median reads per work` | 0 | - |

Top 5 authors by `Read entries`: Emma Orczy 43, Elizabeth von Arnim 18, George MacDonald 17, Thomas Hardy 14, Thomas Love Peacock 10, the same authors and numbers as `vw_q1_reads_by_author`. Different numbers by author show that the filter crosses `bridge_work_author` (D95). Query duration 6.6 s, the first one after the deployment. The full comparison with the views is step 10.4.

### First run of `nb_refresh_semantic_model` (step 10.2, D96, D97)

Development workspace, 2026-12-22, activity `refresh_semantic_model` of `pl_load_gold`, after automatic updates of `sm_literary` were turned off in the model settings (D96):

| What | Value |
| --- | --- |
| Activity run (start to end) | 13:22:22 to 13:22:51, 29 s (33 s execution duration) |
| Call of `refresh_dataset` until the request ID | 4.9 s |
| Refresh in the engine (start to end of the request) | 13:22:39.863 to 13:22:45.197, 5.3 s |
| Notebook, from the call to the last poll | 15.6 s |
| Statuses read | `Unknown` (`NotStarted`), then `Completed` (`Completed`), 1 attempt |

- Refresh type `full`: the engine took about 5 s, so for Direct Lake it only reframed the model and copied no data (D97).
- The status values follow the enhanced refresh API of Power BI, as assumed in the notebook: `Unknown` while the request runs, `Completed` at the end.
- The 15.6 s of the notebook include the request and the 5 s polling interval: the refresh itself is about a third of it.
- Automatic updates were turned off before the deployment from the branch and were still off after it: a `fab deploy` of the model does not turn them back on.
- `fab export` of `sm_literary` after the setting was turned off: `definition.pbism` still has empty `settings`, and the only change in the model files is the host of the SQL endpoint in `expressions.tmdl`, now in lower case (the deployed model got it from `$items.Warehouse.wh_gold.$sqlendpoint`). The setting is not in the definition (D96).
- The notebook ID in the monitoring link, `3f64522c-b8ce-4c07-a9c0-a417674b848b`, is the ID of `nb_refresh_semantic_model` in the development workspace: its rule is in `deploy/parameter.yml`.

### Quality tables in gold (step 10.3, D98)

Development workspace, 2026-12-22: deployment from the branch with `check_result`, `work_book_link` and their procedures, then a run of `pl_load_gold`. Rows read in the SQL editor of `wh_gold`:

| Table | Rows | Expected |
| --- | --- | --- |
| `check_result` | 44 | 44 results per run (phase 8) |
| `work_book_link` | 202 | 202 pairs after D70 (phase 7) |

Measures of the quality page in `sm_literary` after the two tables, their relationship and six measures were added in the web editor (2026-12-22, DAX query with the REST API `executeQueries`, development workspace):

| Measure | Value | Check |
| --- | --- | --- |
| `Checks` | 44 | as `check_result` |
| `Checks passed` / `Checks not passed` | 43 / 1 | the known warning of phase 8 (2 pairs whose author is born after the work) |
| `Last check run` | 2026-12-22 13:57:48 UTC | run of `quality_silver` before the load |
| `Matched pairs` | 202 | as `work_book_link` |
| `Average match score` | 0.987 | - |
| `Works on Gutenberg` | 183 | 202 pairs link 183 works, as `Share on Gutenberg` in step 10.1 |

### First queries of the report after a framing (step 10.3, D96)

Development workspace, 2026-12-23. `rpt_literary` deployed from the branch (D99); then a run of `pl_load_gold`, whose refresh of `sm_literary` ran from 09:02:54 to 09:03:00 UTC. Pages opened one after the other in the built-in browser of the Claude app, each one reloaded in full to repeat it. Durations of the query requests as seen by the browser (Resource Timing), so network included:

| Page (query requests) | First opening after the framing | Second opening | Third opening |
| --- | --- | --- | --- |
| Most read (4), 09:04 UTC | 0.24 to 0.33 s | 0.35 s | 0.17 to 0.22 s |
| By decade (2), 09:06 UTC | 0.42 to 0.45 s | 0.17 to 0.19 s | - |
| Data quality (3), 09:06 UTC | 4.05 to 4.10 s | 0.13 to 0.18 s | - |

- The page Data quality shows the cost of the first queries: about 4 s against less than 0.2 s. It is also the only page that reads `check_result`.
- The page Most read, the first one opened, shows no such cost, although its fact table is emptied and filled at every load like `check_result`. The reason is not known: which columns were already in memory could not be read, because `executeQueries` rejects the DAX `INFO` functions tried (`INFO.STORAGETABLECOLUMNSEGMENTS`, `INFO.STORAGETABLECOLUMNS`, `INFO.TABLES`).
- One measurement per page, on the 1% to 5% samples: an order of magnitude, to be repeated on the full subset (phase 11). The page Gutenberg was not measured.
- The first opening of Most read sent its queries only 23 s after the start of the page load, against 3 to 7 s for the others: time spent by the portal before the queries, not by the model.

### Report compared with the views of Q1-Q4 (step 10.4)

Development workspace, 2026-12-23, same data as the last load of gold. The views were queried in the SQL editor of `wh_gold`; the values of `rpt_literary` were read from the elements of the page in the browser, with no slicer or filter applied by hand.

| Page and visual | Compared with | Result |
| --- | --- | --- |
| Most read, works | `vw_q1_reads_by_work`, rank up to 10 | Same 11 works and numbers: two works tie in tenth place with 5 entries, and the Top N filter keeps both |
| Most read, authors | `vw_q1_reads_by_author`, rank up to 10 | Same 10 authors and numbers |
| Most read, total | `fact_reading_log`, shelf "Already Read" | 244 in both |
| By decade, ratings | `vw_q2_ratings_by_decade` | Same number of ratings and average in all 13 decades |
| By decade, share | `vw_q4_availability_by_decade` | Same share in all 14 decades, 1930 included (0%) |
| Gutenberg, reads per work | `vw_q3_reads_by_availability` | Average 1.08 (yes) and 0.15 (no), median 0 in both |
| Gutenberg, card and table total | sum of `vw_q4_availability_by_decade` | 183 of 506, 36.2% |
| Gutenberg, table by author | `vw_q4_availability_by_author` | Same numbers for the 20 authors with at least 3 works; the only difference found is in the authors with the same name, below. The other rows were compared only by their number and total |

**Authors with the same name.** The views group by `author_key`, the report by `name`. Four names have two keys each, so the report has 465 rows against 469 authors:

| Name | View: works per key | Report | Reason |
| --- | --- | --- | --- |
| David Gray | 1 + 1 | 2 | two different works, added up in one row |
| Lilian Bell | 1 + 1 | 2 | two different works, added up in one row |
| Frederick Houk Law | 1 + 1 | 1 | one work listed under both keys, counted once |
| Sarah Stickney Ellis | 1 + 1 | 1 | one work listed under both keys, counted once |

- The works of the 465 rows add up to 555. The bridge has 557 pairs without the "Unknown" row, and the two works listed under both keys explain the difference of 2.
- Whether two keys are the same person or two people is not known: not checked in Open Library.
- No title is shared by two works among those read at least once, so the chart of the works is not affected.
- `Works on Gutenberg` is blank in the report where the view gives 0 (for example Carolyn Sherwin Bailey, 0 of 3).
- The chart of the authors does not leave out the "Unknown" author, as the comment of the view asks. It has no effect on this sample: the only work of that author is the "Unknown" one, which has no entry.

**After the two fixes** (2026-12-23, deployed from the branch to the development workspace): `Works on Gutenberg` shows 0 for the 311 authors without a linked work and is never blank, no "Unknown" row appears in the table, and the total is still 183 of 506. The chart of the authors has the filter that leaves out "Unknown" and shows the same 10 authors and numbers. The report opens on the page Most read. Not tried, because the data has no such case: what the Top N filter does if "Unknown" is among the ten most read.

**After the fixes of the review** (2026-12-23, deployed from the branch to the development workspace, checked by the user): the page Data quality has the new titles and the same values (44 checks, 43 passed, 1 not passed, 202 pairs); the pages Most read and By decade work as before, with the decades no longer summed by default.

**Axis of the decades** (2026-12-23, deployed from the branch to the development workspace, checked by the user): with the categorical axis the page By decade names all 13 decades with ratings (1800 to 1920) and all 14 decades with works (1800 to 1930, the last at 0%), in order; 1940 is no longer shown.

### Phase 10 in the main workspace

Main workspace, 2026-12-23, after the merge of the pull request of phase 10 (10:31 UTC), a `fab deploy` from `main` and a run of `pl_load_gold`:

| What | Value |
| --- | --- |
| Run of `pl_load_gold` in main (`fab job run-list`) | 10:36:32 to 10:39:39 UTC, 3 min 7 s, Completed |
| `Last check run` in the report of main | 2026-12-23 10:37 |
| Last run of `pl_load_gold` in the development workspace | 08:59:57 to 09:03:22 UTC, whose `Last check run` is 09:00 |

The time in the report can only come from the run in main: the report reads the model of its own workspace, and the model the `wh_gold` of main. This confirms the relative path (D99) and the replacement of the SQL endpoint and of the Warehouse ID in the model. The other values of the four pages were not compared with the development workspace.

## Phase 11 - Testing and optimisation

### First run of `nb_silver_openlibrary` on the full subset (step 11.1, D101)

Development workspace, 2026-12-23, notebook run alone, `openlibrary_sample_percent` = 100, staging tables of snapshot 2026-11-30, code not changed. From the first to the last log line: 10:58:06 to 11:08:44 UTC, 10 min 38 s, without the start of the session.

| Part of the notebook | Log lines (UTC) | Time |
| --- | --- | --- |
| Context and check of the snapshots | 10:58:06 to 10:58:23 | 17 s |
| Works: JSON, one row per key, counts | 10:58:23 to 11:03:07 | 4 min 44 s |
| Authors | 11:03:07 to 11:04:37 | 1 min 30 s |
| Years from the texts | 11:04:37 to 11:05:03 | 26 s |
| Bridge | 11:05:03 to 11:05:30 | 27 s |
| Ratings and reading log | 11:05:30 to 11:06:22 | 52 s |
| Subset filter | 11:06:22 to 11:07:29 | 1 min 7 s |
| Rejected records | 11:07:29 to 11:08:01 | 32 s |
| Load of the `dbo` tables | 11:08:01 to 11:08:44 | 43 s |

The times come from the log lines, so the time between two cells is counted in the second one.

| Table | Rows, 5% sample | Rows, full subset | Inserted by the MERGE |
| --- | --- | --- | --- |
| `ol_works` | 506 | 10,032 | 9,526 |
| `ol_authors` | 469 | 5,138 | 4,669 |
| `ol_work_authors` | 557 | 10,912 | 10,355 |
| `ol_ratings` | not compared | 2,925 | overwritten |
| `ol_reading_log` | not compared | 40,969 | overwritten |

- No row updated or deleted: the works of the sample are all in the full subset, with the same values (D31).
- Works outside the subset: 37,708,392 without a year (89.5%), 3,900,599 outside the period, 290,677 without a fiction subject, 219,043 without subjects, 376 criticism, 159 published before the birth of their authors (D70). With the 10,032 of the subset they add up to the 42,129,278 readable works.
- Fiction in any year: 1,809,158 works, of which 1,615,009 (89.3%) without a year.
- First unreadable records: 11 works, reason `schema_mismatch`, written to `staging.ol_rejected` (D32). The samples had none.
- Finding the reasons and the examples of those 11 records took 57 s (11:02:01 minus 11:01:03): one more pass over the 42 million cached works.
- 84 author keys named by the works are not in the authors dump (53,101 pairs, D35).
- **Known novel left out:** The Strange Case of Dr. Jekyll and Mr. Hyde (`/works/OL24156W`) is excluded as `criticism`, the case that D37 accepted for the annotated editions. On the 1% sample the rule excluded 4 works, here 376: to be looked at.

### Works excluded as criticism (step 11.1, D102)

Development workspace, 2026-12-23, temporary cell in the session of the run above, before the change of the rule. Entries of the reading log:

| Works of the period with a fiction subject | Works | "Already Read" | All entries |
| --- | --- | --- | --- |
| In the subset | 10,032 | 4,808 | 40,969 |
| Excluded as criticism, with a subject that starts with `fiction` or `juvenile fiction` | 144 | 3,531 | 36,572 |
| Excluded as criticism, the others | 232 | 50 | 486 |

- The 376 works hold 3,581 of 8,389 "Already Read" entries (42.7%) and 37,058 of 78,027 entries (47.5%).
- Most read among them: Pride and Prejudice (631 "Already Read"), Alice's Adventures in Wonderland (367), The Strange Case of Dr. Jekyll and Mr. Hyde (310), Crime and Punishment (292), The Art of War (270), The Scarlet Letter (233), The Wonderful Wizard of Oz (221).
- Of the 232 others, the 25 read by eye are essays about literature, except Aesop's Fables (25 "Already Read") and a few doubtful ones; Vita nuova (5) is lost too.

### Second run of `nb_silver_openlibrary` on the full subset, with D102 (step 11.1)

Development workspace, 2026-12-23, same staging tables, after a `fab deploy` from the branch. From the first to the last log line: 11:26:34 to 11:39:12 UTC, 12 min 38 s.

| Table | Before D102 | After D102 | Written |
| --- | --- | --- | --- |
| `ol_works` | 10,032 | 10,171 | MERGE version 5: 139 inserted, 0 updated, 0 deleted |
| `ol_authors` | 5,138 | 5,529 | 391 inserted, 0 updated, 0 deleted |
| `ol_work_authors` | 10,912 | 11,396 | 484 inserted, 0 deleted |
| `ol_ratings` | 2,925 | 4,951 | overwritten |
| `ol_reading_log` | 40,969 | 76,165 | overwritten |

- 1.4% more works bring 86% more entries of the reading log.
- Works outside the subset: `criticism` 233 (376 before), `before_author_birth` 163 (159 before), the other reasons unchanged. Of the 144 works with a subject that starts with the genre, 139 enter the subset, 4 fall under D70 and 1 is still criticism, because that subject contains the criticism itself.
- Of the 10 examples logged among the 139 works, 3 look like essays from their title (The development of the English novel, Die Vorläufer der modernen Novelle, Mittelalter und Renaissance): the examples are the first by key, not a random sample, so this is not a measure of the error.
- The 139 works have 484 author pairs, 3.5 each, against 1.1 for the others.
- **The time varies on the same input:** the cell of the works took 7 min 27 s against 4 min 44 s. The examples of the 11 rejected records took 83 s (57 s before) and the step to one row per key 141 s (55 s before). The reason is not known yet (steps 11.4 and 11.5).

### First run of `nb_silver_linking` on the full subset (step 11.1)

Development workspace, 2026-12-23, notebook run alone after the run above. From the first to the last log line: 11:45:05 to 11:53:22 UTC, 8 min 17 s, against 4 min 21 s to 8 min 4 s as an activity on the 5% sample (which includes the start of the session).

| Measure | 5% sample | Full subset |
| --- | --- | --- |
| Candidate pairs | 61,426 (514 works) | 1,240,301 (10,171 works) |
| Cross product | 38,883,586 | 769,425,979 |
| Reduction ratio | 0.998420 | 0.998388 |
| Works without a candidate | 7 | 155 |
| Rows of `work_book_links` | 202 (506 works) | 4,055 |
| Works linked | 183 (36.2%) | 3,467 (34.1%) |

| Part of the notebook | Time |
| --- | --- |
| Normalisation, Gutenberg | 1 min 1 s |
| Normalisation, Open Library | 27 s |
| Blocking | 1 min 22 s |
| Similarities, histograms and years | 1 min 36 s |
| Year veto | 44 s |
| Score | 43 s |
| Matches and near misses | 1 min 32 s |
| Best title (D58) | 29 s |
| Write and comparison | 23 s |

The times come from the log lines, so the time between two cells is counted in the second one.

- **20 times the pairs, about the same time:** most of the time does not depend on the number of pairs. Every line of the log is one or more Spark jobs; which part of the time they take is to be read in the Spark UI (step 11.4).
- **Blocks:** 1,629 shared by both sources. The largest is `W420` (wells, wallace, walsh, ...) with 419 books x 115 works = 48,185 pairs, 3.9% of the candidates. Then `S530` 40,114, `H400` 33,120, `B620` 33,020, `B650` 31,257.
- **From the pairs to the links:** 4,086 pairs with a title similarity of at least 0.90, minus 4 discarded by the year veto and 2 below the score threshold, give 4,080 matches; D58 drops 25 of them and leaves 4,055.
- Against version 13 of the table (the 202 pairs of the sample): 3,853 added, 0 removed, 0 changed.
- Several books for 244 works (volumes, translations, duplicate ebooks); several works for 139 books (the same work recorded more than once in Open Library).

**Errors seen in the log, read by eye.** This is not a measure of precision and recall: those of D60 to D63 are on the 5% sample.

| Rule | Pairs | Reading |
| --- | --- | --- |
| Year veto (D55), title >= 0.90 | 4 | All 4 look like true matches lost for a wrong or different year: Songs of the army of the night, A wreath of cloud, The devil's admiral, The pearl lagoon |
| Score below 0.80 (D54), title >= 0.90 | 2 | Both true matches lost, for a long form of the name of the author (Maud Diver) |
| Best title (D58) | 25 | 9 false matches avoided (books of the same series: Mother West Wind, Raggedy Ann, Columbia High). 16 true matches lost: 6 more editions of works that keep a link, and 10 works that lose their only one, because a duplicate of the work has the exact title |

- 12 works at most lose their link for D54 and D58, and up to 4 more for D55, against 3,467 linked: the rules are not changed.

### First run of `pl_load_all` on the full subset (step 11.1)

Development workspace, 2026-12-23, `force_openlibrary` = true and `accept_row_changes` = true. Start 12:37:44 UTC, end about 13:07:55 UTC: 30 min 11 s, against about 23 min 14 s for the first run on the 5% sample.

| Activity | Start (UTC) | Duration |
| --- | --- | --- |
| `bronze_gutenberg` | 12:37:44 | 25 s |
| `bronze_openlibrary` | 12:37:44 | 39 s |
| `silver_gutenberg` | 12:38:09 | 1 min 5 s |
| `new_openlibrary_dump` (If Condition) | 12:38:24 | 18 min 15 s |
| - `staging_openlibrary` | 12:38:24 | 8 min 37 s |
| - `silver_openlibrary` | 12:47:02 | 9 min 35 s |
| `silver_linking` | 12:56:38 | 8 min 8 s |
| `quality_silver` | 13:04:50 | 1 min 35 s |
| `refresh_silver_endpoint` | 13:06:25 | 34 s |
| `load_gold` | 13:07:00 | 20 s |
| `refresh_semantic_model` | 13:07:21 | 34 s |

- `silver_openlibrary` is the longest activity, and three activities take 87% of the run: staging, silver and linking.
- The same notebook took 10 min 38 s and 12 min 38 s when run alone, without the start of the session.
- Rows in silver: the same counts as the notebooks run alone just before (10,171 works, 5,529 authors, 11,396 pairs, 4,951 ratings, 76,165 entries of the reading log, 4,055 links).
- Quality: 44 results, 36 passed, 8 warnings, no blocking failure. Six are the changes in the number of rows against the last good run, expected and accepted for this run (D77). The other two:
  - `ol_work_authors_born_before_work`: 79 pairs of 11,396 (0.7%) with an author born in the year of the work or later. They pass D70 because the year of another author of the same work is not known.
  - `ol_authors_life_possible`: 1 author with impossible years. Not looked at.
- Longest texts, in bytes: title 505 of 2,000, name 81 of 500, keys 18 and 20 of 50, shelf 17 of 50.

### Second run of `pl_load_all` on the full subset (step 11.2)

Development workspace, 2026-12-23, same snapshots, `force_openlibrary` = true and `accept_row_changes` = false. Start 13:24:39 UTC, end about 13:57:25 UTC: 32 min 46 s. `staging_openlibrary` 8 min 37 s, `silver_openlibrary` 11 min 37 s, `silver_linking` 8 min 36 s, `load_gold` (the child pipeline) 3 min 11 s.

Rows and sums of the surrogate keys in `wh_gold`, read before and after the run. **Identical in every cell:**

| Table | Rows | Distinct keys | Sum of the surrogate keys |
| --- | --- | --- | --- |
| `dim_work` | 10,172 | 10,172 | 8366742351732680604152 |
| `dim_author` | 5,530 | 5,530 | 32795401637696314348179 |
| `bridge_work_author` | 11,397 | - | 78493931459783062073084 (both keys) |
| `fact_rating` | 4,951 | - | 3833274851633431941672 (`work_sk`) |
| `fact_reading_log` | 76,165 | - | 58165763605743356593286 (`work_sk`) |
| `work_book_link` | 4,055 | - | 3336365683147885989421 (`work_sk`) |

- Rows of the dimensions: silver plus the "Unknown" row. The bridge has one more row too.
- Silver: the three MERGE of Open Library wrote no new version; ratings and reading log were overwritten with the same number of rows; `work_book_links` has 0 pairs added, removed or changed against the version before.
- Quality: 44 results, 42 passed and the 2 warnings on the data of the first run (79 pairs, 1 author). Every change in the number of rows is 0.0%, so the first full run is now the reference.
- The sum of the keys needs `CAST(work_sk AS DECIMAL(38,0))`: the values of `IDENTITY` in the Warehouse are large, and the sum of 10,172 of them overflows `BIGINT`.

### Names and titles held by more than one key, full subset (step 11.2, D100)

Development workspace, `wh_gold`, 2026-12-23. Names and titles compared without case, "Already Read" entries, each work counted once per name, as the report does.

- 121 names have more than one author key, 139 titles more than one work key.
- **None of the 25 most read names has more than one key.** The first ten: Lewis Carroll 637, Jane Austen 635, Robert Louis Stevenson 558, Dostoevsky 410, L. Frank Baum 381, Sun Tzu 270, Nathaniel Hawthorne 241, H. G. Wells 212, Arthur Conan Doyle 161, Victor Hugo 113.
- The most read repeated title, "Plays (36)", is in position 93.
- A first version of the query added up the entries of every key, so a work listed under three keys of the same name counted three times: Carol Della Chiesa came out ninth with 174 entries, and is not among the first 25 when each work counts once.
- Open Library also lists translators and editors as authors (Carol Della Chiesa translated Pinocchio). None was noticed among the 25 most read names.

### Failure test: source unavailable (step 11.3.1, D103)

Development workspace, 2026-12-23. `gutenberg_catalog_url` changed by hand in the `dev` value set to a file that does not exist on the mirror, then `pl_load_all` run with the default parameters. Local times (UTC+1).

| Activity | Start | Duration | Outcome |
| --- | --- | --- | --- |
| `bronze_gutenberg` | 15:29:21 | 28 s | Failed, `HTTP Error 404: Not Found` |
| `bronze_openlibrary` | 15:29:21 | 43 s | Succeeded, no new dump |
| `new_openlibrary_dump` | 15:30:05 | 2 s | Succeeded, staging and silver of Open Library not run |
| `bronze_gutenberg`, retry of the pipeline | 15:34:50 | 42 s | Failed, same error |

- `silver_gutenberg`, `silver_linking` and `load_gold` are not in the list of activities: they did not run, so silver and gold were not touched.
- From the first activity to the last failure: about 6 min 10 s, 5 of them spent waiting for the retry, which cannot help with a 404. The notebook itself did not retry: a 404 is not one of the errors that can go away.
- The email of `act_load_all_failure` arrived at 15:35 (the minute only is known), the same minute in which the second attempt ended. First test of the alert after its deployment (D90).
- Weak point found: the log said `HTTP Error 404: Not Found` without the URL. `with_retries` in `nb_bronze_common` now logs the operation and the URL before it gives up.

After `fab deploy` from the branch, `nb_bronze_gutenberg` read the right URL again (`Skipped ... already downloaded`), and a HEAD request on the wrong one logged `HEAD <url> failed (attempt 1 of 3), no new attempt: HTTP Error 404: Not Found`.

### Failure test: corrupted file (step 11.3.2, D103)

Development workspace, 2026-12-23. The first half of the original catalogue (2,801,229 of 5,602,458 bytes) written to `Files/gutenberg/2099-01-01/pg_catalog.csv.gz`, a new folder that is the most recent one, then `nb_silver_gutenberg` run on its own.

- The notebook chose the truncated file and failed with `FAILED_READ_FILE.NO_HINT` (SQLSTATE `KD001`), which names the file.
- The error came at the first count, before the log line with the number of records: the MERGE is in a later cell, so silver was not changed.
- The check of the header passed, because it reads only the start of the file. The record count of D23 was not reached, and would not have been compared: it applies only to the snapshot 2026-11-08.
- The error of Spark is the only protection: the SHA-256 of the manifest is not compared with the file before it is read.
- A new run of the ingestion does not repair such a file, because a file with its final name is never downloaded again: it must be removed by hand first.

### Failure test: bad data (step 11.3.3, D103)

Development workspace, 2026-12-23. The header and the first 40% of the records of the original catalogue (31,907 of 79,769) written as a valid file to `Files/gutenberg/2099-01-02/pg_catalog.csv.gz`, then `pl_load_all` run with the default parameters. Local times (UTC+1).

| Activity | Start | Duration | Outcome |
| --- | --- | --- | --- |
| `bronze_openlibrary` | 16:09:56 | 44 s | Succeeded, no new dump |
| `bronze_gutenberg` | 16:09:56 | 29 s | Succeeded |
| `silver_gutenberg` | 16:10:26 | 1 min 5 s | Succeeded |
| `new_openlibrary_dump` | 16:10:40 | 2 s | Succeeded |
| `silver_linking` | 16:11:32 | 8 min 6 s | Succeeded; the longest run measured so far |
| `load_gold` (child pipeline) | 16:19:39 | 1 min 43 s | Failed in `quality_silver` |

| Table | Last good run | This run | Change | Check |
| --- | --- | --- | --- | --- |
| `pg_books` | 78,518 | 30,670 | -60.9% | blocking |
| `pg_book_authors` | 109,121 | 40,294 | -63.1% | blocking |
| `work_book_links` | 4,055 | 2,523 | -37.8% | warning |

- 44 results: 39 passed, 5 failed (2 blocking, 3 warnings, 2 of them the known ones on the data). Every check on single rows and on references passed: only the comparison with the last good run saw the problem (D76, D77).
- The activities after `quality_silver` in `pl_load_gold` depend on its success, so gold was not loaded. The email arrived at 16:21, the minute in which the run ended.
- Silver was changed before the checks: the MERGE deleted 47,848 books and 68,827 author entries (D42). The gate protects gold, not silver.
- The MERGE also updated 2,531 books, which was not expected. Likely an artefact of the test: the file was written again by Python with `\n` at the end of the records, and titles now show `\r\n` inside, a line break that Spark may have read differently in the original file. Not verified; the repair run should update the same 2,531 books back.
- `gutenberg_freshness` passed with an age of -26,308 days: a snapshot dated in the future is not reported.
- A first attempt at 15:59 failed in `bronze_gutenberg`, most likely because the temporary cell that writes the test file was still saved in the notebook: Fabric saves a notebook on its own, and a pipeline runs every cell in it.

**Repair of silver.** The two test folders removed from bronze, then `pl_load_all` run with the default parameters, start 16:46:02 local time. All the activities succeeded: `silver_gutenberg` 1 min 19 s, `silver_linking` 9 min 5 s (again the longest measured), `load_gold` (child pipeline) 3 min 20 s; about 14 min in total.

| Table | Inserted | Updated | Deleted | Rows |
| --- | --- | --- | --- | --- |
| `pg_books` | 47,848 | 2,531 | 0 | 78,518 |
| `pg_book_authors` | 68,827 | 0 | 0 | 109,121 |
| `work_book_links` | 1,532 pairs added | 0 | 0 | 4,055 |

- The counts mirror those of the bad load, the 2,531 updates included: the same number of books changed in both directions, which agrees with an effect of the test file. The two versions of the table were not compared row by row.
- Quality: 42 passed, the 2 known warnings, every change in the rows 0.0%. The comparison was with the run of 13:54 UTC, the last good one, and not with the blocked run in between (D76), so `accept_row_changes` was not needed.

### Failure test: interruption halfway, part A, cancelled pipeline (step 11.3.4, D103)

Development workspace, 2026-12-23. `pl_load_all` run with `force_openlibrary` = true and `accept_row_changes` = false, and cancelled while `silver_openlibrary` was running. Local times (UTC+1).

| Activity | Start | Duration | Outcome |
| --- | --- | --- | --- |
| `bronze_openlibrary` | 17:21:59 | 54 s | Succeeded |
| `bronze_gutenberg` | 17:21:59 | 39 s | Succeeded |
| `silver_gutenberg` | 17:22:38 | 1 min 5 s | Succeeded |
| `new_openlibrary_dump` | 17:22:54 | 10 min 59 s | Cancelled |
| - `staging_openlibrary` | 17:22:55 | 8 min 36 s | Succeeded |
| - `silver_openlibrary` | 17:31:32 | 2 min 22 s | Cancelled |

- The cancellation reached the notebook: its log stops at 16:32:11 UTC, after the count of the works in staging. The `dbo` tables are written only by the last cell, so they were not touched.
- No retry of the cancelled activity, although its policy has one; `silver_linking` and `load_gold` did not run.
- The email arrived at 17:34, right after the cancellation (about 17:33:54). It was not expected: the rule listens to `ItemJobFailed` only (D89), so a cancelled run of the pipeline appears to be reported with that event too. The event itself was not read.
