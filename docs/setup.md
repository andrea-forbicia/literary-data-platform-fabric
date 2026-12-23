# Setup

How to recreate the project on another Microsoft Fabric account. First version, written at the end of phase 3: it covers the environment and the deployment. Later phases add their own steps: ingestion (step 7), cleaning (step 8), linking of the two sources (step 9), the star schema and the report (step 10) and the weekly pipeline with its schedule and alert (step 11).

Every step below was done on the original account on 2026-12-15, but not yet in one run from start to end: "Not tried yet" at the end lists what is missing. Menu names of the Fabric portal change often, so the steps describe what to do, not where to click.

## What you need

- A Microsoft Fabric account with a **trial capacity** (or any capacity). No paid feature is used. The original project runs on a trial of size FTL64.
- **Python 3.12** and **git** on your computer. Nothing else: all the computation happens in Fabric.
- Permission to create workspaces in your tenant.

The workspaces are not connected to Git (D11 in `docs/decisions.md`): the repository is published with the Fabric CLI, so the tenant setting that allows GitHub does not matter.

## 1. Create the two workspaces

In the Fabric portal, create two workspaces and assign both to the capacity:

| Workspace | Use |
|---|---|
| `literary-data-platform-prod` | Main workspace: receives deployments from `main` only |
| `literary-data-platform-dev` | Development workspace: receives deployments from the feature branches |

Any other names work: write them in `deploy/config.yml` (step 3). Leave both workspaces empty: **do not create lakehouses or other items by hand** (see "Rules that matter").

## 2. Install the Fabric CLI

From the root of the repository, in PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r deploy/requirements.txt
```

`deploy/requirements.txt` pins `ms-fabric-cli` and `fabric-cicd`. The `fab` command exists only in a terminal where `.venv` is active: activate it again in every new terminal.

If PowerShell refuses to run `Activate.ps1` because running scripts is disabled (execution policy), allow scripts for the current window only, then activate again. This did not happen on the original account.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## 3. Name your workspaces in the configuration

Edit `deploy/config.yml` and write your two workspace names under `core.workspace` (`dev` and `main`). This is the only file with workspace names (D11). Nothing else needs to change:

- `deploy/parameter.yml` replaces the IDs written in the notebooks with the IDs of your workspaces at deployment time (D13). Its rules look for the IDs that are in the repository, so they work on any account.
- The variable library `vl_literary` has the value sets `dev` and `main`, activated by the deployment (D15).

## 4. Sign in

```powershell
fab auth login
```

Choose **Interactive with a web browser** and sign in with the account that can use the two workspaces. On Windows this option opens the Windows account picker, not a browser. Run the command from a normal PowerShell window: from a terminal embedded in another application the picker may stay hidden behind the other windows.

Check:

```powershell
fab auth status
fab ls
```

`fab ls` must list both workspaces, with the names of `deploy/config.yml` and the suffix `.Workspace`.

## 5. Deploy

Before every deployment, in the same terminal, set the two values of the failure alert (D89, D90). They are not in the repository: the address is personal, and the tenant changes with the account.

```powershell
$env:LDP_ALERT_EMAIL = "<address that receives the failure alert>"
$env:LDP_TENANT_ID = "<ID of your Microsoft Entra tenant>"
```

`fab auth status` shows the tenant ID of the account you signed in with. An unset variable stops the deployment before anything is published, with the error `Environment variable reference '$ENV:...' could not be resolved`. The variables live only in the terminal where they are set: set them again in every new terminal. Check both before deploying:

```powershell
$env:LDP_ALERT_EMAIL; $env:LDP_TENANT_ID
```

Development workspace, from a feature branch:

```powershell
fab deploy --config deploy/config.yml --target_env dev
```

Main workspace, from `main` only:

```powershell
git switch main
git pull
fab deploy --config deploy/config.yml --target_env main
```

`fab deploy` asks you to confirm before it starts; answer yes. With `-f` it does not ask.

Measured on the original account (`docs/metrics.md`): the first deployment to an empty workspace took about 39 seconds, before the Warehouse tables and the variable library were added to the repository; a later deployment to the development workspace, with the Warehouse tables, took about 50 seconds, of which about 35 to 40 for the Warehouse alone. The first deployment with everything to an empty workspace has not been timed. A deployment creates the missing items in this order (read in the fabric-cicd code): the workspace folders (`bronze`, `silver`, `gold`, `report`, `orchestration`), the variable library, the Warehouse with its tables, the two lakehouses with their SQL analytics endpoints, the notebooks, the semantic model, the report, the pipelines and the Activator. Later deployments update the same items: they never create copies, never remove items (`unpublish.skip: true`) and never copy data.

## 6. Check the result

Replace `<workspace>` with the name of the workspace you deployed to.

1. The items and their folders:

   ```powershell
   fab ls <workspace>.Workspace -l
   ```

2. Both lakehouses have schemas (expected `dbo`):

   ```powershell
   fab get <workspace>.Workspace/lh_bronze.Lakehouse -q properties.defaultSchema
   fab get <workspace>.Workspace/lh_silver.Lakehouse -q properties.defaultSchema
   ```

3. The active value set of the variable library (expected `dev` or `main`):

   ```powershell
   fab get <workspace>.Workspace/vl_literary.VariableLibrary -q properties.activeValueSetName
   ```

4. The notebooks are bound to the lakehouse of their own workspace. Export one and compare its two IDs with the IDs of `lh_bronze` and of the workspace; the export runs nothing:

   ```powershell
   New-Item -ItemType Directory -Force $env:TEMP\nb-check
   fab export <workspace>.Workspace/nb_bronze_openlibrary.Notebook -o $env:TEMP\nb-check --format .py -f
   Select-String -Path $env:TEMP\nb-check\nb_bronze_openlibrary.Notebook\notebook-content.py -Pattern '"default_lakehouse(_workspace_id)?":'
   fab get <workspace>.Workspace/lh_bronze.Lakehouse -q id
   fab get <workspace>.Workspace -q id
   ```

   `default_lakehouse` must be the ID of `lh_bronze` and `default_lakehouse_workspace_id` the ID of the workspace. Do not run `nb_bronze_openlibrary` to check this: it downloads about 5 GB (step 7).

   Repeat the check on one notebook of the folder `silver`, for example `nb_silver_gutenberg`, against the ID of `lh_silver`: the silver notebooks are bound to `lh_silver` and read bronze through a OneLake path built at run time (D22).

The deployment log does not say whether the ID replacements of `deploy/parameter.yml` found anything: check 4 is the proof. When the notebooks run (step 7), their first log line repeats it: workspace, default lakehouse and `vl_literary.environment`.

## 7. Load bronze

The ingestion notebooks download the source files from their public URLs into the Files area of `lh_bronze`. Nothing is uploaded by hand.

In the Fabric portal, open the folder `bronze` of the workspace and run, one at a time, all the cells of:

1. `nb_bronze_gutenberg`: the Project Gutenberg catalogue, about 5.6 MB, in `Files/gutenberg/<date>/`.
2. `nb_bronze_openlibrary`: the four Open Library dumps, **about 5.05 GB in total**, in `Files/openlibrary/<date>/`. On the original account it took about 17 minutes. Do not stop it while the biggest file (`works`, about 4.1 GB) downloads: it prints nothing until the file is complete.

Each notebook logs one `Downloaded` line per file, with size, duration and SHA-256. A second run logs `Skipped ... already downloaded` and downloads nothing. If a run stops halfway, run it again: complete files are skipped and only the interrupted one starts again. Check the result:

```powershell
fab ls <workspace>.Workspace/lh_bronze.Lakehouse/Files/openlibrary -l
```

Each date folder holds the original files and a `_manifest.json` with URL, size, SHA-256 and `Last-Modified` of each file. In phase 9 a pipeline runs these notebooks.

## 8. Load silver

The silver notebooks clean the bronze files into Delta tables of `lh_silver`: the schema `staging` holds a raw copy of the Open Library dumps, the schema `dbo` the clean tables (`docs/data-model.md`). Step 7 must be complete first.

In the Fabric portal, open the folder `silver` of the workspace and run all the cells of each notebook, in this order:

1. `nb_silver_gutenberg`: the catalogue into `dbo.pg_books` and `dbo.pg_book_authors`. It does not depend on Open Library and can run at the same time as the next one.
2. `nb_staging_openlibrary`: a Delta copy of the four dumps in `staging` (about 10.5 GB on OneLake for the dump of 2026-11-30). On the original account it took about 8.5 minutes, most of it for `works`, which Spark reads with a single task. It runs once per Open Library snapshot.
3. `nb_silver_openlibrary`, **only after `nb_staging_openlibrary` has finished**: it reads `staging`, takes the sample and the subset, and loads `dbo.ol_works`, `dbo.ol_authors`, `dbo.ol_work_authors`, `dbo.ol_ratings` and `dbo.ol_reading_log`. It stops if the staging tables do not all come from the same snapshot.

Do not run `nb_silver_common`: it only defines the functions that the other notebooks include with `%run` (D45).

The sample size and the subset come from `vl_literary`: `openlibrary_sample_percent` (5 on the original account since phase 6, D57; 1 before), `subset_year_from` and `subset_year_to`. Each notebook logs, as its first line, the workspace, the default lakehouse and `vl_literary.environment`; then the rows read, discarded and written. Your counts depend on the snapshots you downloaded: the ones of the original account are in `docs/metrics.md`. `nb_silver_gutenberg` compares the record count with the measured one only on the catalogue of 2026-11-08 (D23).

A second run on the same snapshot writes nothing new: the logs say `the MERGE wrote no new version` for every merged table, and the counts stay the same. The ratings and the reading log are rewritten with the same rows (D3). When a new monthly dump arrives, run step 7, then `nb_staging_openlibrary`, then `nb_silver_openlibrary`: new records are inserted, changed ones updated, and the ones no longer in the dump deleted (D42).

Optional: `nb_test_silver_merge`, after the two silver notebooks, checks the MERGE on a synthetic second snapshot (D43). It only reads `dbo`, works on copies in the schema `test`, and drops them when every check passes; a failed check stops the run and leaves the copies for inspection.

## 9. Link the two sources

`nb_silver_linking` finds which Gutenberg books hold which Open Library works, and writes the pairs with their score to `dbo.work_book_links`. Step 8 must be complete first, both `nb_silver_gutenberg` and `nb_silver_openlibrary`.

In the Fabric portal, open the folder `silver` and run all the cells of `nb_silver_linking`. There is nothing to configure: weights and thresholds are constants of the notebook (D54, D55), and the rule that produced a pair is stored in its column `match_rule`. The last cell logs the rows written: 202 on the original account with the 5% sample (206 before D70) and the snapshots of `docs/metrics.md`. Your count depends on your snapshots and on the sample size.

The table is overwritten in full at every run (D59). A second run on the same data logs `0 pairs added, 0 removed, 0 with a changed score or rule`, although it writes a new Delta version. An empty result, a null key or a repeated pair stops the run before the write. Run this notebook again after every new load of step 8.

Optional: `nb_test_linking`, after `nb_silver_linking`, draws the matches and the works without a match to read by hand for the precision (D60) and the recall (D62). It only reads tables and writes nothing: the verdicts of the original account are in `docs/metrics.md`. The same data and the same seeds give the same sample.

Optional: `nb_test_normalize` tests the text rules of the linking (`normalize_title` and `normalize_name` of `nb_silver_common`) on cases written in the notebook. It reads and writes no table, and ends with `All 22 title cases and 13 name cases passed`; a case that differs stops it with an error. Run it after every change of those rules.

## 10. Check silver and load gold

The pipeline `pl_load_gold` runs the quality checks of `nb_quality_silver`, refreshes the SQL analytics endpoint of `lh_silver` with `nb_refresh_silver_endpoint` (D86), because the endpoint can lag behind a Spark write, then runs the stored procedure `usp_load_gold`, which loads the star schema of `wh_gold` from silver (`docs/data-model.md`), and at the end refreshes the Direct Lake semantic model `sm_literary` with `nb_refresh_semantic_model` (D96, D97). Gold is loaded only if no blocking check fails (D79). Steps 8 and 9 must be complete first. The deployment has already created the pipeline, and the tables, views and procedures of the Warehouse.

1. Turn off the automatic updates of the semantic model, once per workspace: in the folder `report`, open the settings of `sm_literary` (the `...` menu of the item, then Settings), section Refresh, and turn off **Keep your Direct Lake data up to date** (D96). The setting is not part of the model definition, so the deployment cannot set it; a later `fab deploy` leaves it off (tried on 2026-12-22). With the setting on, the model could be reframed in the middle of a load of gold.

2. Open the folder `orchestration` and run `pl_load_gold` with the default parameter `accept_row_changes = false`. All four activities must end as succeeded; the last one, `refresh_semantic_model`, logs `Refresh ended with status Completed`. The first run of the checks has nothing to compare the rows with, and passes; its counts become the reference of the next runs.

3. Read the answers, for example `SELECT * FROM dbo.vw_q3_reads_by_availability;`. The counts of the original account are in `docs/metrics.md`.

4. Open the report `rpt_literary` in the folder `report`: its four pages (Most read, By decade, Gutenberg, Data quality) must show data, and `Last check run` on Data quality must be the time, in UTC, of the run of point 2. An older time means that the model was not refreshed, or that the report is bound to the model of another workspace (D99). What every measure calculates is in `docs/data-model.md` (Semantic model and report).

If the checks fail, the two refreshes and the procedure are not run: gold keeps the data of the last good load, and the report shows it. The reason is in the log of the notebook and in `lh_silver.quality.check_results`:

```sql
SELECT check_name, table_name, severity, status, wrong_rows, error
FROM lh_silver.quality.check_results
WHERE run_id = (SELECT TOP 1 run_id FROM lh_silver.quality.check_results ORDER BY checked_at DESC)
  AND status <> 'passed';
```

A large change in the number of rows made on purpose, such as a larger sample, is accepted by one run with the pipeline parameter `accept_row_changes` set to `true` (D77, D88), chosen when the run starts: the pipeline itself does not change. Warnings never stop the load: read them in the same table.

`dim_work` and `dim_author` have one row more than their silver table, the "Unknown" row. A second run changes nothing in gold, and adds 44 rows to `quality.check_results`. Without the pipeline, `EXEC dbo.usp_load_gold;` in the SQL editor loads gold with no quality check: only an empty silver table stops it (errors 50001 to 50007).

## 11. Run the whole flow and schedule it

`pl_load_all` runs steps 7 to 10 in one run: both bronze notebooks, Open Library staging and silver only when bronze downloaded a new dump (D85), Gutenberg silver, the linking, and then `pl_load_gold` as a child (D80). The diagram is in `docs/architecture.md` (Orchestration).

1. Run `pl_load_all` once by hand, from the folder `orchestration`, with the default parameters. All activities must end as succeeded. On the original account it took about 23 minutes the first time and about 12 minutes when no new Open Library dump was found (`docs/metrics.md`). A second run changes no MERGE table: the notebooks are idempotent.

   Two parameters, both `false` by default:

   | Parameter | Set it to `true` when |
   |---|---|
   | `force_openlibrary` | Open Library silver must be loaded again without a new dump, for example after a change of its rules |
   | `accept_row_changes` | the number of rows changes on purpose, for one run (D77, D88) |

2. Test the failure alert, which the deployment published as `act_load_all_failure` (D89). The simplest test is a temporary Fail activity in `pl_load_all`, not connected to the others: run the pipeline and wait for the email, which comes when the whole run ends (about 13 minutes on the original account). Then deploy again, so that the pipeline is again the one of the repository. If no email comes, check the two variables of step 5.

3. Schedule the weekly run. A schedule is not part of the pipeline, so `fab deploy` does not publish it: `deploy/schedule.py` applies `deploy/schedules.json` (Monday 03:00 UTC) to the workspace of one environment of `deploy/config.yml` (D91). On another account, first change `endDateTime` in `deploy/schedules.json` to the end of your own trial. In the terminal of step 4, with `.venv` active:

   ```powershell
   python deploy/schedule.py --env main --enable
   ```

   The script creates the schedule, or updates the one that exists by its ID, and prints what Fabric stored. A later `fab deploy` keeps the schedule (tried on 2026-12-22). Running it again changes nothing and says `updated` with the same ID. It sets the start time five minutes after the moment it runs, because a start time in the past runs the pipeline at once: run on Monday between 02:55 and 03:00 UTC, the first run is the following Monday.

   To check that the schedule starts the pipeline, put the next run a few minutes ahead (at least 6), then put the file configuration back:

   ```powershell
   python deploy/schedule.py --env dev --enable --test-minutes 10
   fab job run-list literary-data-platform-dev.Workspace/pl_load_all.DataPipeline
   python deploy/schedule.py --env dev --disable
   ```

   In `fab job run-list` the run started by the schedule shows the invoke type `Schedule`, the runs started by hand `Manual`. Use your own workspace name in the path.

4. Turn the schedule off when nobody needs new data, so that the trial capacity is not used:

   ```powershell
   python deploy/schedule.py --env main --disable
   ```

   On the original account the schedule is turned on only in the main workspace, and stays off in the development one.

## Working with the repository

The repository is the only source. Changes made in the Fabric portal come back to the repository before the next deployment, otherwise the deployment overwrites them.

| Item | From Fabric to the repository |
|---|---|
| Notebook | `fab export <workspace>.Workspace/<name>.Notebook -o fabric/<folder> --format .py -f` |
| Variable library | `fab export <workspace>.Workspace/<name>.VariableLibrary -o fabric/<folder> -f` |
| Data pipeline | `fab export <workspace>.Workspace/<name>.DataPipeline -o fabric/<folder> -f` |
| Activator | `fab export <workspace>.Workspace/<name>.Reflex -o fabric/<folder> -f`, then put back `alert-recipient@example.invalid` and `tenant-id-placeholder` in place of the real address and tenant ID (D90) |
| Semantic model | `fab export <workspace>.Workspace/<name>.SemanticModel -o fabric/<folder> -f`, then put back the `logicalId` of the repository in `.platform` (D99) |
| Report | `fab export <workspace>.Workspace/<name>.Report -o fabric/<folder> -f`, then put back the `logicalId` in `.platform` and the relative path in `definition.pbir` (D99) |
| Schedule | Not exported: change `deploy/schedules.json` and run `deploy/schedule.py` (D91) |
| Lakehouse | Not exportable: its definition is two small files written by hand (D12) |
| Warehouse | Not exportable with the CLI: the SQL database project comes from the REST API `getDefinition` (D14) |

`docs/architecture.md` (Deployment) lists what the CLI exports and deploys for every item type.

## Rules that matter

- **Lakehouses must be created by the deployment, not by hand.** Schemas are enabled only when the lakehouse is created. A lakehouse that already exists without schemas stays without schemas, and the deployment reports no error (D12).
- **Export notebooks with `--format .py`.** The default is `.ipynb`. In the `.py` format a blank line of a markdown cell is `# ` with a trailing space: `#` alone is dropped by Fabric. `.editorconfig` keeps editors from trimming that space; check that your editor follows it. A magic command such as `%run nb_bronze_common` is written as is in its cell, not commented: `# MAGIC %run ...` is imported wrongly.
- **Close a notebook in the browser before a deployment.** An open editor can save an older version over the deployed one.
- **The output folder of `fab export` must exist**, otherwise the export fails with `No such file or directory`.
- **A notebook exported from your own workspace brings your IDs.** Add a rule for them to `deploy/parameter.yml` (one rule per lakehouse ID and one for the workspace ID), or the notebook keeps pointing to your development workspace when deployed to the main one (D13).
- **A pipeline exported from your own workspace brings your IDs too**: notebook, Warehouse, workspace and the SQL endpoint of the Warehouse. Add a rule for each to `deploy/parameter.yml`, with `item_type: "DataPipeline"`. A new export writes `logicalId` as all zeros in `.platform`: put back the GUID of the repository.
- **A pipeline that invokes another refers to it by the logical ID of the child, not by a rule.** `fab export` writes the ID of the child in the source workspace in `referenceName`: after every export of `pl_load_all`, put back the `logicalId` of `pl_load_gold.DataPipeline/.platform`. The deployment then publishes the child first and replaces the logical ID with the ID of the child in the target workspace (D84).
- **The report refers to its semantic model by a relative path.** `fab export` writes in `definition.pbir` a connection with the workspace name and the model ID of the source workspace: after every export of `rpt_literary`, put back `"datasetReference": { "byPath": { "path": "../sm_literary.SemanticModel" } }`. The deployment turns the path into the logical ID of the model and then into the ID of the model in the target workspace, so `sm_literary` must keep a real `logicalId` in `.platform`: with the all-zeros one of the export the report would not be bound to the model (D99). `git diff` before the commit shows both changes.
- **A destructive change to a Warehouse table that holds rows stops the deployment.** Adding a nullable column works; dropping a column or changing its type fails with `data loss might occur` until the table is emptied (D14).
- **An object removed from the Warehouse project stays in the Warehouse.** The deployment does not drop it: use `DROP` in the SQL editor of each workspace (D14).
- **A notebook added to a pipeline needs its ID rule too.** Every notebook run by a pipeline has a `DataPipeline` rule in `deploy/parameter.yml` for its ID in the source workspace, also when the pipeline still refers to it by its logical ID: the next `fab export` writes the real ID.
- **`fab deploy` does not publish schedules.** Run `deploy/schedule.py` after the deployment to a new workspace (D91).
- **Queries on the Warehouse run in the Fabric SQL editor.** The Fabric CLI cannot get a token for the SQL endpoint (`AADSTS65002`).

## Not tried yet

- A deployment of the **whole current repository to an empty workspace**. The main workspace was filled in two deployments: the lakehouses and the notebook first, when it was empty, then the variable library and the Warehouse table (2026-12-15, about 76 s). Both deployments worked and all four checks passed in both workspaces (value set `main` in the main one), but no single deployment has created everything at once. The stored procedures of `wh_gold` read `lh_silver`, and the Warehouse is published before the lakehouses: in an empty workspace `lh_silver` does not exist yet at that point, and it is not known whether the deployment accepts it (D64).
- A deployment to a workspace of **another account**. The configuration has no account-specific value except the workspace names, but this path has only been tried with two workspaces of the same account.
- The **failure alert after a deployment**: the deployed `act_load_all_failure` was checked on an export, but no failed run has been sent through it since.
