# Roadmap

Read only the steps of the current phase (named in `docs/status.md`).

Legend: `[ ]` to do, `[x]` done. A phase is closed when all its steps are done, including the documentation step.

## Phases

The order is that of a real data project: first understand what is needed and what the sources offer, then design, build layer by layer, automate and release.

| Phase | Name | Outcome |
| --- | --- | --- |
| 1 | Analysis and requirements | Questions to answer, verified sources, defined scope |
| 2 | Design | Architecture, data model and conventions written down |
| 3 | Environment | Fabric workspaces deployed from the repository, lakehouses and warehouse ready |
| 4 | Ingestion (bronze) | Original files of both sources in OneLake |
| 5 | Cleaning (silver) | Clean, typed Delta tables, updated with MERGE |
| 6 | Source integration | Gutenberg books linked to Open Library works, with precision and recall |
| 7 | Analytical model (gold) | Star schema |
| 8 | Data quality | Checks that block bad data |
| 9 | Orchestration | Scheduled pipeline that can be rerun |
| 10 | Semantic model and report | Power BI report |
| 11 | Testing and optimisation | Failure tests passed, performance measured |
| 12 | Release | Project that can be recreated from scratch by following the README |
| Extra | Extensions | Only if there is time left |

**Trial expiry.** The report only arrives in phase 10, so the trial capacity must be managed carefully:

- phases 1 and 2 do not need Fabric: if the trial is not active yet, activate it only in phase 3;
- record the expiry date in `docs/status.md` and give every phase a target date;
- work on a small sample in phases 4-10; the full subset is loaded in phase 11;
- if time runs short, cut in this order: extensions, reading log, extra report pages.

## Phase 1 - Analysis and requirements

- [x] 1.1 Write the questions the platform must answer, for example: most read works, ratings by decade, share of works with a text available on Gutenberg.
- [x] 1.2 Analyse Project Gutenberg: catalogue columns, licence, access rules, update frequency. Start from what the open source version has already verified.
- [x] 1.3 Analyse Open Library: dump format, real size of every file, availability of past snapshots, fields of authors, works, ratings and reading log.
- [x] 1.4 Check whether language and year are available on works or only on editions: the subset filter depends on it.
- [x] 1.5 Check whether ratings and reading log contain user identifiers; if so, plan to discard them.
- [x] 1.6 Define the scope: fiction 1800-1930, filtered on works only (D2). The texts of the Gutenberg books are out of scope: they served the AI layer, which is not part of this project.
- [x] 1.7 Documentation: `docs/dataset.md`.

## Phase 2 - Design

- [x] 2.1 Draw the architecture: flow from the sources to the report, with the Fabric items of every layer.
- [x] 2.2 Design the data model:
  - [x] 2.2.1 Silver tables, keys and relationships.
  - [x] 2.2.2 Draft of the star schema, with the grain of every fact table, starting from the questions of step 1.1.
- [x] 2.3 Decide, with two options proposed each time:
  - [x] 2.3.1 A single lakehouse with one schema per layer, or one lakehouse per layer.
  - [x] 2.3.2 Gold in the Lakehouse or in a Warehouse with T-SQL.
  - [x] 2.3.3 Ingestion with a notebook or with the Copy data activity.
  - [x] 2.3.4 Parameters in the variable library or in the notebook parameter cell.
  - [x] 2.3.5 Layout of the items in the repository: folders per layer or flat.
  - [x] 2.3.6 How to test the code in Fabric before the merge, given that the workspace is connected to `main`.
- [x] 2.4 Documentation: `docs/decisions.md` with the choices and the discarded alternatives, architecture diagram.

## Phase 3 - Environment

- [x] 3.1 Activate the trial capacity, if it is not active yet, and record the expiry date.
- [x] 3.2 Create the main workspace and the development workspace (D10) and assign the capacity to both.
- [x] 3.3 Install the Fabric CLI, sign in and write the deployment configuration for the two workspaces, with the removal of items turned off (D11). The connection to GitHub planned at first is blocked by the tenant.
- [x] 3.4 Create `lh_bronze`, `lh_silver` and `wh_gold` (D5, D6).
- [x] 3.5 Try the full round trip with a minimal notebook: `fab deploy` to the development workspace; change in Fabric, `fab export` and commit. Deploy twice and check that nothing is duplicated or lost.
- [x] 3.6 Check what the CLI exports and deploys and what it does not, also for the Warehouse (if its tables cannot be deployed in a reproducible way, go back to a lakehouse for gold, D6), and what happens to the default lakehouse of the notebooks: a notebook in the development workspace must write to the lakehouse of that workspace. To be verified before any data is written (D10).
- [x] 3.7 Create the variable library (D8) with the value sets `sample` and `full` (replaced by the value sets `dev` and `main`, D15): source URLs, paths, subset, sample size. Check whether the active value set is deployed, and whether the library can set the default lakehouse of the notebooks.
- [x] 3.8 Documentation: first version of `docs/setup.md`.

## Phase 4 - Ingestion (bronze)

- [x] 4.1 Rules shared by all sources:
  - [x] 4.1.1 Save the original files, unchanged, in `Files/<source>/<date>/` of `lh_bronze` (D16).
  - [x] 4.1.2 Do not download again or overwrite a file that already exists.
  - [x] 4.1.3 Give the final name only to a complete download; limited retries and a generic User-Agent.
  - [x] 4.1.4 Save a manifest: URL, date, size, SHA-256, `Last-Modified`.
- [x] 4.2 Project Gutenberg: download `pg_catalog.csv.gz` from the PGLAF mirror.
- [x] 4.3 Open Library: download authors, works, ratings and reading log. **Above 5 GB in total my confirmation is required.**
- [x] 4.4 Rerun the ingestion and check that nothing is downloaded again or duplicated.
- [x] 4.5 Documentation: sizes and durations in `docs/metrics.md`, note on ingestion in `docs/learning/phase-4.md`.

## Phase 5 - Cleaning (silver)

- [x] 5.1 Project Gutenberg:
  - [x] 5.1.1 Read the CSV with an explicit schema, handling quoted fields that contain a line break.
  - [x] 5.1.2 Check the number of records against the 79,769 of `docs/dataset.md`, if the snapshot is the same.
  - [x] 5.1.3 Type the columns and keep only `Type` = `Text`, counting the discarded rows.
  - [x] 5.1.4 Normalise the authors: split multiple values, separate the name from the dates, create the bridge table.
- [x] 5.2 Open Library:
  - [x] 5.2.1 Read the `.gz` files (not splittable: a single partition), repartition and save as Delta.
  - [x] 5.2.2 Extract the fields from the JSON with an explicit schema; set unreadable records aside instead of losing them.
  - [x] 5.2.3 Normalise free-text dates to a year.
  - [x] 5.2.4 Create the bridge table between works and authors.
  - [x] 5.2.5 Clean ratings and reading log.
  - [x] 5.2.6 Apply the subset filter, counting the works lost for a missing year or missing subjects.
- [x] 5.3 Incremental load:
  - [x] 5.3.1 Deduplicate the source, then MERGE on the source key, updating only the more recent revisions. Ratings and reading log are fully overwritten instead (D3).
  - [x] 5.3.2 Decide what to do with records that disappear from the new snapshot.
  - [x] 5.3.3 Test with two snapshots, or with a second sample built for the purpose and declared as such.
- [x] 5.4 Rerun the notebooks and check that the counts do not change.
- [x] 5.5 Documentation: rows read, discarded and written in `docs/metrics.md`, note in `docs/learning/phase-5.md`.

## Phase 6 - Source integration

- [x] 6.1 Normalise titles and authors of both sources (case, accents, punctuation, first name-surname order).
- [x] 6.2 Reduce the comparisons with blocking.
- [x] 6.3 Compute a similarity score and choose the threshold.
- [x] 6.4 Define a rule for books that match several works.
- [x] 6.5 Save the matches with their score and the rule used.
- [x] 6.6 Precision: check at least 50 matches by hand.
- [x] 6.7 Recall: check a sample of the unmatched books by hand and estimate how many had a corresponding work.
- [x] 6.8 Documentation: precision, recall and sampling method in `docs/metrics.md`, note in `docs/learning/phase-6.md`.

## Phase 7 - Analytical model (gold)

- [x] 7.1 Confirm the draft of step 2.2.2 against the real data.
- [x] 7.2 Work, author and date dimensions, with surrogate keys that stay stable between runs.
- [x] 7.3 Decide whether the dimensions keep history (SCD type 1 or type 2).
- [x] 7.4 "Unknown" row in the dimensions for facts without a match.
- [x] 7.5 Fact tables: ratings and reading log.
- [x] 7.6 Handle the many-to-many relationship between works and authors without double counting.
- [x] 7.7 Answer the questions of step 1.1 in SQL.
- [x] 7.8 Documentation: star schema diagram and note in `docs/learning/phase-7.md`.

## Phase 8 - Data quality

- [x] 8.1 Decide the tool: PySpark checks with a log table (D71).
- [x] 8.2 Unique and non-null keys; facts without a dimension.
- [x] 8.3 Plausible years, valid language codes, ratings within the allowed range.
- [x] 8.4 Change in the number of rows compared with the previous load; snapshot freshness.
- [x] 8.5 Separate blocking checks from warnings, and save every result in the log table.
- [x] 8.6 Place the checks before gold is written, so that a blocking error does not reach the report.
- [x] 8.7 Documentation: list of the checks with reason and severity, note in `docs/learning/phase-8.md`.

## Phase 9 - Orchestration

- [x] 9.1 Build the pipeline: bronze → silver → integration → checks → gold.
- [x] 9.2 Choose the schedule per source (monthly for Open Library, weekly for Gutenberg) and decide whether one or two pipelines are needed.
- [x] 9.3 Dependencies, parameters, retries and timeouts; refresh of the SQL analytics endpoint of `lh_silver` before gold is loaded (D6).
- [x] 9.4 Stop on blocking checks and send an alert on failure.
- [x] 9.5 Turn the schedule on, verify it, and turn it off when not needed to save capacity.
- [x] 9.6 Documentation: pipeline diagram and note in `docs/learning/phase-9.md`.

## Phase 10 - Semantic model and report

- [x] 10.1 `sm_literary` semantic model in Direct Lake: relationships and DAX measures.
- [x] 10.2 Decide how the model is refreshed at the end of the pipeline.
- [x] 10.3 Report with two or three pages that answer the questions of step 1.1, plus one on data and matching quality.
- [x] 10.4 Compare the numbers in the report with the SQL queries of step 7.7.
- [x] 10.5 Documentation: list of the measures, screenshots and note in `docs/learning/phase-10.md`.

## Phase 11 - Testing and optimisation

- [x] 11.1 Run the whole pipeline on the full subset.
- [x] 11.2 Run it twice and check that it creates no duplicates. Count the authors and works with the same name again (D100).
- [ ] 11.3 Test the failures, caused for real in the development workspace (D103):
  - [x] 11.3.1 Source unavailable.
  - [x] 11.3.2 Corrupted file.
  - [x] 11.3.3 Bad data.
  - [ ] 11.3.4 Interruption halfway, and the restart after it (D85).
- [ ] 11.4 Read runs, durations and consumption in the monitoring hub and find the slowest step.
- [ ] 11.5 Optimise only where needed: partitions, joins, small files (`OPTIMIZE`, V-Order), measuring before and after.
- [ ] 11.6 Define table maintenance, including `VACUUM` and its effect on time travel.
- [ ] 11.7 Documentation: results in `docs/metrics.md`, note in `docs/learning/phase-11.md`.

## Phase 12 - Release

- [ ] 12.1 Check the deployment method (D11) on a new account and list the manual steps that are left.
- [ ] 12.2 Search the code for IDs, workspace names and absolute paths.
- [ ] 12.3 Recreate everything in an empty workspace by following only `docs/setup.md`, and fix what is missing.
- [ ] 12.4 README: goal, architecture, installation, choices, limits, measured numbers, screenshots.
- [ ] 12.5 Save screenshots and a short video before the trial expires.
- [ ] 12.6 Prepare `docs/interview.md`, including the comparison with the open source version.
- [ ] 12.7 Update the CV, only with numbers taken from `docs/metrics.md` and tools actually used.

## Extensions, only if there is time left

- [ ] E.1 Open Library editions: ISBN, language and publisher. The dump should exceed 5 GB, so my confirmation is required before the download.
- [ ] E.2 Streaming with Eventstream and Eventhouse, replaying ratings or reading log as events. If the data only has the date, declare in the README that it is a simulation.
