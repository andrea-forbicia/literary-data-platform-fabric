# Decisions

Technical and scope decisions, one record per decision: context, decision, alternatives considered, consequences. New decisions are appended at the end; a decision that changes is marked as superseded, not deleted.

## D1. Theme of the analysis: readers and availability

- **Status:** accepted (step 1.1, 2026-12-14)
- **Context:** the questions the platform answers decide which data is needed, the grain of the fact tables and the dimensions.
- **Decision:** focus on what is read and rated, and on whether free availability on Project Gutenberg goes together with more reading. The questions are in `docs/requirements.md`.
- **Alternatives considered:**
  - *Catalogue and coverage* (works per author and period, completeness of the data). Less data to download and simpler, but the measures would be almost only counts of catalogue records, which makes a weak star schema and report.
- **Consequences:**
  - Ratings and reading log are needed, with a larger volume to load.
  - The link between the two sources is required to answer two of the four questions, so its quality must be measured.
  - The contents of the two dumps must be verified before the design (step 1.3).

## D2. Subset: fiction 1800-1930, filtered on works only

- **Status:** accepted (step 1.6, 2026-12-14); reviewed and kept in step 5.2.6 (2026-12-16), after the loss was measured
- **Context:** the starting idea, taken from `literary-data-platform`, was English-language fiction from about 1800 to 1930. Open Library works have no language, and about half of the works read in a first check have no publication year. Language is only on editions, in a dump of 12.7 GB.
- **Decision:** filter the works on year and fiction subject, without the editions dump. The scope becomes fiction 1800-1930, with no guarantee on the language. Project Gutenberg is not filtered by language either, so that a work in another language is not reported as unavailable when its text exists.
- **Alternatives considered:**
  - *Add the editions dump.* Language and missing years could be recovered from the editions, so the filter would be faithful and fewer works would be lost. It means 12.7 GB more, in a gzip file that Spark reads with a single task, on a trial capacity that expires.
- **Consequences:**
  - The sources to download stay at about 5 GB.
  - Works without a year or without subjects are lost. The results describe the works that Open Library documents well, probably the better known ones. The loss is measured in phase 5.
  - The README must not describe the subset as English-language.
- **Review in step 5.2.6:** profiled on the 1% sample of the dump of 2026-11-30 (421,002 readable works, `docs/metrics.md`), only 44,123 works have a year and 5,212 have a year from 1800 to 1930; with a broad fiction pattern on the subjects, 135 remain. Of the 19,197 works with a fiction-like subject, 17,089 (89%) have no year: the year, not the subjects, is what loses most of the fiction. Scaled by 100, the full dump would give in the order of 13,500 works (an estimate, not a measure). The decision is kept: the loss is measured and declared, the subset is large enough for the questions of `docs/requirements.md` at full volume, and the editions dump stays extension E.1, now with a measured reason. Recovering the year from the editions was discarded for now: 12.7 GB more on a trial capacity, and the earliest edition in Open Library is not the first publication, so many works with only modern reprints would still fall after 1930; how many would be recovered cannot be known without the download.

## D3. Ratings and reading log: original rows, fully overwritten

- **Status:** accepted (step 2.2.1, 2026-12-14)
- **Context:** the two dumps have no user or event identifier. Identical rows exist (0.5% of the ratings and 3.9% of the reading log entries read in a first check, see `docs/data-model.md`) and can be different users. Without a unique key, a MERGE cannot tell which row to update, and removing identical rows would probably delete real readers.
- **Decision:** silver keeps one row per source row, without deduplication, and both tables are fully overwritten from every dump.
- **Alternatives considered:**
  - *Rows aggregated by work, day and rating (or shelf), with a count.* It gives a unique key and allows a MERGE, but the detail is lost already in silver, and the MERGE must also delete the combinations that disappear from the source.
- **Consequences:**
  - A rerun gives the same result, and entries removed from the source disappear, because every dump is a complete snapshot.
  - Uniqueness cannot be checked: the check is on the number of rows read, discarded and written.
  - The two tables are rewritten completely at every load.
  - The project shows both load patterns: incremental with MERGE for works and authors, full for ratings and reading log.

## D4. Grain of the fact tables: one row per event

- **Status:** accepted (step 2.2.2, 2026-12-14)
- **Context:** the grain says what one row of a fact table is, and the measures depend on it. Ratings and reading log entries have no identifier and no attributes besides work, day and rating (or shelf).
- **Decision:** one row per rating and one row per reading log entry, the finest grain available.
- **Alternatives considered:**
  - *One row per work, day and rating (or shelf), with a count.* It loses no information and gives a unique key, but averages must be weighted by the count: a plain average would be wrong without any visible error. In the rows read in a first check it would remove only 0.6% of the ratings and 7.5% of the reading log entries.
- **Consequences:**
  - Measures are simple: count of the rows, average of the rating.
  - `fact_reading_log` has no numeric measure (factless fact table).
  - There is no unique key to check: the number of rows is compared with silver.
  - The saving of the alternative was measured on a partial, not random sample. It can be measured again on the full subset in phase 11.

## D5. One lakehouse per layer, in a single workspace

- **Status:** accepted (step 2.3.1, 2026-12-14)
- **Context:** the medallion layers can be separated with schemas inside one lakehouse, or with one item per layer.
- **Decision:** one item per layer in the same workspace: `lh_bronze`, `lh_silver` and an item for gold, whose type is decided in step 2.3.2. The lakehouses are schema-enabled, which is the default in the portal, and the tables stay in the `dbo` schema.
- **Alternatives considered:**
  - *A single lakehouse with one schema per layer.* Fewer items to create and shorter names, but the layers share the same item and SQL endpoint, and it differs from the pattern recommended by Microsoft Learn.
  - *One workspace per layer.* Microsoft Learn recommends it for control and governance per layer. With one developer and a trial capacity it only adds workspaces to connect to Git.
- **Consequences:**
  - Permissions can be set per layer, and report users only need gold.
  - A notebook has one default lakehouse: the tables of the other layers are written as `lakehouse.schema.table`, without the workspace name.
  - Every notebook must be linked to the right default lakehouse on a new account: to be documented in `docs/setup.md`.

## D6. Gold in a Warehouse, loaded with T-SQL

- **Status:** accepted (step 2.3.2, 2026-12-14). To be confirmed in phase 3, when the deployment is tried (D11).
- **Context:** Lakehouse and Warehouse both store Delta tables in OneLake. A lakehouse is written with Spark and its SQL endpoint is read-only; a Warehouse is written with T-SQL and supports transactions over several tables.
- **Decision:** gold is a Warehouse, `wh_gold`, loaded with T-SQL from `lh_silver`.
- **Alternatives considered:**
  - *A third lakehouse, `lh_gold`, loaded with PySpark.* One language and no change of engine, but stable surrogate keys must be managed by hand, a load that stops halfway leaves tables of different dates, and the project would not show any T-SQL development.
- **Consequences:**
  - Surrogate keys come from `IDENTITY` columns. The values are unique but not consecutive, and a dimension that is emptied and reloaded gets new keys: dimensions are updated with MERGE.
  - Dimensions and facts can be loaded in one transaction.
  - Primary and foreign keys can only be declared as `NOT ENFORCED`: the quality checks are still needed.
  - Silver is read through the SQL analytics endpoint of `lh_silver`, which can lag behind a Spark write: the pipeline refreshes it before loading gold.
  - The tables of the Warehouse must be deployable from the repository (D11). If it does not work in phase 3, gold goes back to a lakehouse; bronze and silver do not change.

## D7. Ingestion with notebooks

- **Status:** accepted (step 2.3.3, 2026-12-14)
- **Context:** five compressed files are downloaded from public URLs and saved unchanged. The rules of phase 4 also require skipping files already present, giving the final name only to complete downloads, and a manifest with URL, date, size, SHA-256 and `Last-Modified`. The real date of an Open Library dump must be read from the redirect of the `_latest` URL.
- **Decision:** the download is done in Python notebooks, run by the pipeline.
- **Alternatives considered:**
  - *Copy data activity in the pipeline.* It is the standard Data Factory tool, with retries and monitoring built in, and it can copy files unchanged from HTTP. The documentation of the HTTP connector does not describe checksums or a manifest, so a notebook would be needed anyway and the logic would be split in two. It also needs a connection for each site, to be created again by hand on a new account.
- **Consequences:**
  - All the download logic is in one place, in Git, and can be reviewed in a pull request.
  - Retries, timeouts and interrupted downloads must be handled in the code.
  - A compute session stays busy during the download, also for the 4 GB works dump: the duration is recorded in `docs/metrics.md`.
  - Data Factory is used for the orchestration (phase 9).

## D8. Shared parameters in a variable library

- **Status:** accepted (step 2.3.4, 2026-12-14). The value sets `sample` and `full` are replaced by one value set per environment (D15).
- **Context:** source URLs, paths, subset years and sample size are used by several items and must be in a single place. The project is developed on a sample and loads the full subset in phase 11.
- **Decision:** shared values are in a Fabric variable library, with two value sets: `sample` and `full` (replaced in step 3.7: a default value set with the sample values, and the value sets `dev` and `main`, D15). The parameter cell of a notebook is used only for values that change at every run, for example a date to load again.
- **Alternatives considered:**
  - *Only the parameter cell of each notebook.* Simple, and the standard way for a pipeline to pass values to a notebook, but a value used by several notebooks is repeated, and moving from the sample to the full subset means changing several places.
- **Consequences:**
  - Moving from the sample to the full subset means changing values in the repository, not the code: the values of the `main` value set, with a commit (D15). The first plan, changing the active value set, does not work with `fab deploy`, which sets the active value set at every deployment.
  - The T-SQL of the Warehouse is not among the items that can read the library: the pipeline passes the values to gold.
  - Checked in phase 3: the active value set is not part of the item definition, so it is not in Git; `fab deploy` sets it (D15). The default lakehouse of the notebooks is set by `deploy/parameter.yml`, not by the library (D13).

## D9. One folder per layer, under `fabric/`

- **Status:** accepted (step 2.3.5, 2026-12-14). The folders stay; the Git connection is replaced by the deployment of D11.
- **Context:** the Git integration mirrors the folders of the workspace in the repository and the other way round, so one choice sets both.
- **Decision:** the workspace is connected to the `fabric/` folder of the repository, with the folders `bronze`, `silver`, `gold`, `orchestration` and `report`.
- **Alternatives considered:**
  - *All the items at the same level.* Simpler, and the name prefixes already group the items by type, but the list gets long and does not show the flow of the data.
  - *Connecting the workspace to the root of the repository.* The Fabric items would be mixed with the documents.
- **Consequences:**
  - Repository and workspace show the medallion architecture at first sight.
  - After moving an item in Fabric, the change must be committed before an update, otherwise the structure in Git overwrites the one in the workspace.
  - Empty folders are not saved in Git: each one appears with its first item.

## D10. A development workspace to test the code before the merge

- **Status:** accepted (step 2.3.6, 2026-12-14). The two workspaces stay; they are deployed with the CLI instead of being connected to a branch (D11).
- **Context:** there is no local Spark, so code can only be tested in Fabric. A workspace is connected to one branch at a time, and the main one follows `main`.
- **Decision:** a second workspace for development, connected to the feature branch and reused for every branch. After the test: pull request, merge, then update of the main workspace.
- **Alternatives considered:**
  - *A single workspace, switched to the feature branch and back.* Only one workspace, with the data already there, but switching overwrites all its items, the code under test writes to the good tables, and a scheduled run could execute code not yet approved.
  - *A new workspace for every branch.* Full isolation, but with one developer it only adds workspaces to create, fill and delete.
- **Consequences:**
  - The main workspace only contains approved code.
  - Git carries the definitions, not the data: the development workspace is filled by running the pipeline on the sample values of the variable library (D8, D15). From phase 11 the `main` value set holds the values of the full subset.
  - Switching the branch of the development workspace overwrites its items: changes made in Fabric must be committed first.
  - To check in phase 3, before any data is written: the notebooks in the development workspace must write to its own lakehouses. Microsoft Learn describes an auto-binding of the default lakehouse for this.
  - The development workspace is not needed to recreate the project on another account.

## D11. Deployment with the Fabric CLI instead of the Git integration

- **Status:** accepted (step 3.3, 2026-12-14). Confirmed in step 3.5 (sign-in, two deployments with the same item IDs, notebook round trip). Confirmed in step 3.6 for the Warehouse tables, published from a SQL database project (D14).
- **Context:** the plan was to connect the workspaces to GitHub. The tenant setting that allows it is off, which is its default, and only a tenant administrator can change it or delegate it. The code must stay in the personal GitHub repository.
- **Decision:** the workspaces are not connected to Git. The repository is the only source: `fab deploy`, which uses the `fabric-cicd` library, publishes the `fabric/` folder to the development workspace from the feature branch and to the main workspace from `main`. Items built in the Fabric interface (pipeline, semantic model, report) come back with `fab export` and a normal commit.
- **Alternatives considered:**
  - *Azure DevOps as a bridge.* Allowed by the tenant, and it keeps the native **Commit** and **Update** buttons, but every change must be pushed to two repositories, which can diverge.
  - *Asking the administrator to allow GitHub.* It would keep the original design, but it depends on other people. If it is allowed later, the Git integration can be considered again.
  - *Exporting the items by hand from the interface.* No tools, but easy to forget and not reproducible.
- **Consequences:**
  - One repository, and one command to deploy, also on another account.
  - By default a deployment also removes the items of the workspace that are not in the repository. This is turned off in the configuration, so deleted items must be removed by hand.
  - The names of the target workspaces are in the deployment configuration, in one place, and are changed on another account.
  - `fab export` does not include logical IDs: references between items, such as the default lakehouse of a notebook, are set for each workspace with a parameter file.
  - By default the Warehouse is deployed without its tables: the tables are published with the feature flag `enable_warehouse_definition_publish` and a SQL database project in the repository (D14).
  - A deployment always publishes everything and can overwrite changes made in Fabric: export them first.
  - The Git integration, part of the DP-700 exam, is studied but not used.

## D12. Storage items created in the interface, definitions written by hand

- **Status:** accepted (step 3.4, 2026-12-15). Confirmed in step 3.5 for existing items (updated, not copied) and in step 3.6 for new ones: the deployment to the empty main workspace created both lakehouses with `defaultSchema` = `dbo`.
- **Context:** `lh_bronze`, `lh_silver` and `wh_gold` must be in the repository (D11). A lakehouse is schema-enabled only if this is chosen when it is created (D5). The plan was to create them in the interface and save them with `fab export`, but the CLI (version 1.9.0) cannot export Lakehouse and Warehouse items: they are not in its list of exportable types.
- **Decision:** the three items are created in the Fabric interface, in the development workspace. Their definitions in the repository are written by hand and kept minimal: a `.platform` file for each item (type, name, logical ID) and, for each lakehouse, `lakehouse.metadata.json` with `defaultSchema`. `fab deploy` creates a lakehouse with schemas when this file contains `defaultSchema`, and creates the Warehouse empty (changed in step 3.6: the Warehouse folder now holds the SQL database project generated by Fabric, and the deployment creates its tables, D14; only its `.platform` file is still written by hand). From then on the repository is the reference: the main workspace receives them with `fab deploy` after the merge.
- **Alternatives considered:**
  - *Downloading the definitions generated by Fabric with the REST API (`getDefinition` through `fab api`).* The content would be written by Fabric, but the call is asynchronous, the parts must be decoded from base64, it is not certain that the `.platform` file is included, and for the Warehouse it returns a full SQL project that is not needed yet.
  - *Writing the definitions first and creating the items with the first deployment.* The repository would be the source from the first item, but the setting of the schemas would be tried for the first time on a deployment, and a lakehouse without schemas must be deleted and created again.
- **Consequences:**
  - The `.platform` files are written by hand, which is otherwise avoided: here no tool generates them.
  - `fab deploy` matches the items of the workspace by name and type: in step 3.5 it updated the items created in the interface instead of creating copies.
  - The SQL analytics endpoints of the lakehouses are created by Fabric and are not in the repository.
  - A lakehouse is published as an empty shell: `defaultSchema` only matters when the deployment creates it. A lakehouse that already exists without schemas in the target workspace stays without schemas, and the deployment reports no error. On a new account the lakehouses must be created by the deployment, not by hand: to be documented in `docs/setup.md`.

## D13. Default lakehouse of the notebooks replaced at deployment with a parameter file

- **Status:** accepted (step 3.6, 2026-12-15). Confirmed in step 3.6: in the main workspace the deployed notebook holds the IDs of the main `lh_bronze` and of the main workspace (three replacements), and its context cell logs the main workspace both as current workspace and as workspace of the default lakehouse.
- **Context:** a notebook stores the ID of its default lakehouse and of that lakehouse's workspace. The repository holds the IDs of the development workspace, where the notebooks are exported from. Deployed unchanged to the main workspace, a notebook would keep reading and writing the lakehouses of the development workspace (D10). `fab deploy` replaces a workspace ID only when it is the placeholder `00000000-0000-0000-0000-000000000000`, and replaces an item ID only when it is the logical ID of an item of the repository (from its `.platform` file). The IDs exported by Fabric are real IDs of the development workspace, so neither replacement applies to them.
- **Decision:** `deploy/parameter.yml`, referenced by `deploy/config.yml`, holds one `find_replace` rule per ID written in the repository: the ID is the `find_value`, and the `replace_value` is a dynamic variable resolved in the target workspace at deployment time (`$items.Lakehouse.<name>.$id`, `$workspace.$id`), the same for every environment (`_ALL_`). The rules only apply to notebooks.
- **Alternatives considered:**
  - *A regular expression that matches any ID after the lakehouse keys.* It does not depend on the IDs in the repository, so it survives an export from another workspace, but it needs one expression per key and a filter per notebook to tell `lh_bronze` from `lh_silver`, it is harder to read, and a wrong expression replaces the wrong text without errors.
  - *Logical IDs in the notebook metadata.* The native mechanism of fabric-cicd: with the logical ID of `lh_bronze` (from its `.platform` file) as default lakehouse and the placeholder as workspace ID, the deployment replaces both by itself, with no parameter file. But every `fab export` writes the real IDs again, so they would have to be put back by hand after every round trip, and a mistake would go unnoticed.
  - *Default lakehouse set from the variable library with `%%configure`* (step 3.7). Documented on Microsoft Learn: a first code cell `%%configure` with `defaultLakehouse` reads the lakehouse name, lakehouse ID and workspace ID from String variables of the active value set. It is the native mechanism, but the value set `main` would hold the real IDs of the main workspace, written by hand in the repository and different on every account; every notebook would need the cell as its first code cell, it only applies to the session, and support in pure Python notebooks is not documented.
  - *Deployment rules of a deployment pipeline.* The native feature for the same problem, and part of DP-700, but the workspaces are deployed with the CLI, not with a deployment pipeline (D11).
- **Consequences:**
  - The parameter file holds no real ID of the target workspace, and works on another account.
  - The repository still holds the IDs of the development workspace, as Fabric exports them: the round trip of step 3.5 does not change them.
  - A notebook exported from a different workspace brings other IDs, and its rule must be added: to be documented in `docs/setup.md`.
  - Every new default lakehouse (for example `lh_silver` in phase 5) needs its own rule.
  - The deployment log does not report how many rules matched: a wrong `find_value` deploys without errors. The check is the default lakehouse of a notebook exported from the target workspace (`docs/setup.md`, check 4), and the first log line of every ingestion run (workspace, default lakehouse, value set).

## D14. Warehouse tables in a SQL database project, published by `fab deploy`

- **Status:** accepted (step 3.6, 2026-12-15). Confirmed in step 3.6 in the development workspace: `dim_date` deployed from the project, a nullable column added to the table with rows kept, and a dropped column blocked while the table held rows.
- **Context:** by default `fab deploy` publishes `wh_gold` as an empty shell, without its tables. The gold tables must be in the repository and created again on another account, otherwise gold goes back to a lakehouse (D6). fabric-cicd publishes the tables when the Warehouse folder holds a SQL database project (`.sqlproj`) and the feature flag `enable_warehouse_definition_publish` is set. `fab export` cannot export a Warehouse, but the REST API `getDefinition` returns its project, written by Fabric.
- **Decision:** the schema of `wh_gold` is a SQL database project in `fabric/gold/wh_gold.Warehouse`: one `.sql` file per object, describing the desired state. The feature flag is set in `deploy/config.yml`. The project files are generated by Fabric (REST API `getDefinition`), not written by hand.
- **Alternatives considered:**
  - *Warehouse deployed empty, tables created by idempotent T-SQL scripts run by the pipeline.* Predictable, because the scripts only do what they say, but every change to an existing table needs an `ALTER` script written by hand, the full schema is not in one place, and after a deployment the Warehouse has no tables until the pipeline runs.
- **Consequences:**
  - The full schema of gold is in the repository and reviewed in pull requests, like the other items. Database projects are part of DP-700 (lifecycle management).
  - The deployment is state-based: the tool computes the changes. Tried in step 3.6 on `dim_date` with three rows: adding a nullable column runs an `ALTER TABLE ... ADD` and keeps the rows; dropping a column stops the deployment with `Rows were detected. The schema update is terminating because data loss might occur` (the check `BlockOnPossibleDataLoss` looks only for rows, not for values: the column held only NULL). With the table empty, the same deployment dropped the column.
  - A destructive change (dropping a column, changing its type) to a gold table that holds data fails the deployment, with no data lost: it needs a planned step, for example emptying the table and reloading it from silver after the deployment.
  - A deployment that fails on the Warehouse stops there: the items published after it (lakehouses, notebooks) are not published in that run.
  - The Warehouse is published in about 35 to 40 seconds, because the schema is compared, against less than 1 second as an empty shell.
  - A procedure changed by hand in the Warehouse goes back to the version of the repository at the next deployment (phase 7, 2026-12-18).
  - An object removed from the project is not dropped from the Warehouse: a trial procedure deleted from the repository was still there after the next deployment (phase 7, 2026-12-18). It must be dropped by hand with T-SQL in each workspace.
  - The SDK of the project is in preview.

## D15. Value sets of the variable library named after the environments

- **Status:** accepted (step 3.7, 2026-12-15). Replaces the value sets `sample` and `full` of D8. Confirmed in both workspaces: after the deployment from `main` (2026-12-15) the main workspace has `main` as active value set and the context cell logs `vl_literary.environment = main`.
- **Context:** D8 planned two value sets, `sample` and `full`. At every deployment, `fab deploy` activates the value set named like the target environment (`dev`, `main`) and, when there is none, the default value set (read in the fabric-cicd code, `_items/_variablelibrary.py`). With `sample` and `full` every deployment would reset the active value set to the default one.
- **Decision:** the default value set holds the values of the sample. The value sets `dev` and `main` override only the variables that change between the two workspaces. In phase 11, loading the full subset in the main workspace means changing the values of the `main` value set in the repository.
- **Alternatives considered:**
  - *Keep `sample` and `full`, and set the active value set after every deployment* (with `fab set` or the REST API). It follows D8, and moving to the full subset is one command without a commit, but the extra command must run after every deployment: if it is forgotten, the main workspace runs on the wrong values without any error. The active value set of each workspace would not be in the repository.
- **Consequences:**
  - Each workspace gets its value set at every deployment, with no manual step: the same as the stages of a deployment pipeline, which is the use of value sets in DP-700.
  - Moving the main workspace to the full subset is a commit reviewed in a pull request.
  - Sample and full subset cannot be switched inside one workspace by activating another value set: values must change.
  - Tried in step 3.7: the deployment to the development workspace published `vl_literary` first and logged `Active value set changed to 'dev'`; before it the active value set was the default one. The active value set is not part of the item definition (not in the exported files).
  - A pure Python notebook reads the library with `notebookutils.variableLibrary.getLibrary("vl_literary")` (tried in step 3.7: `environment = dev`). Notebooks read only the active value set of their own workspace.

## D16. Bronze files in `Files/<source>/<date>/`, without a layer folder

- **Status:** accepted (step 4.1, 2026-12-15)
- **Context:** the roadmap placed the original files in `Files/bronze/<source>/<date>/`, while the variable library `vl_literary` already held `Files/openlibrary` and `Files/gutenberg`.
- **Decision:** the original files go in `Files/<source>/<date>/` of `lh_bronze`, for example `Files/openlibrary/<date>/`. The source folders are the values of `bronze_openlibrary_path` and `bronze_gutenberg_path` in `vl_literary`.
- **Alternatives considered:**
  - *`Files/bronze/<source>/<date>/`.* The path names its layer even when read out of context (a log, a shortcut), and it is the layout of medallion tutorials that use a single lakehouse. With one lakehouse per layer (D5) the layer is already in the item name, so the folder would repeat it.
- **Consequences:**
  - Same rule as the tables (D5): no layer prefix, because each layer has its own item.
  - A path read alone (`Files/openlibrary/...`) does not say its layer: logs and the manifest must name the lakehouse too.

## D17. Shared ingestion code in a notebook included with `%run`

- **Status:** accepted (step 4.1, 2026-12-15). Tried in the development workspace: `nb_bronze_openlibrary` (pure Python) runs `%run nb_bronze_common` and uses its `get_logger`.
- **Context:** the rules of step 4.1 (temporary name then rename, skip existing files, limited retries, generic User-Agent, SHA-256, manifest) are the same for every source. Only the list of URLs and the way the date is found change.
- **Decision:** the shared functions live in `nb_bronze_common`. Each source has its own notebook (`nb_bronze_openlibrary`, `nb_bronze_gutenberg`) that includes it with `%run nb_bronze_common` and holds only the logic of that source.
- **Alternatives considered:**
  - *One generic notebook `nb_bronze_download` with a parameter `source`, run twice by the pipeline.* One item and no `%run`, but the source-specific logic ends up in branches of the same code, against "one notebook per task", and D8 keeps the parameter cell for values that change at every run.
  - *`notebookutils.notebook.run`.* It runs the shared notebook as a separate child run: its functions are not defined in the session of the caller, so it fits running a step, not sharing functions.
- **Consequences:**
  - The source notebooks depend on the name `nb_bronze_common`, which must be deployed to the same workspace.
  - `%run` runs the shared code in the session of the caller: it uses the default lakehouse of the caller, so `nb_bronze_common` needs none.
  - In the `.py` format of a notebook the magic command is written as is (`%run nb_bronze_common`), not commented: a cell written as `# MAGIC %run ...` was imported by Fabric as the command repeated twice on one line.

## D18. Bronze manifest as a JSON file in each date folder

- **Status:** accepted (step 4.1, 2026-12-15)
- **Context:** step 4.1.4 requires a manifest for every downloaded file: URL, date, size, SHA-256 and `Last-Modified`.
- **Decision:** each date folder of a source holds a `_manifest.json` with one entry per file, for example `Files/openlibrary/<date>/_manifest.json`. An entry is written only after its file has been downloaded completely and renamed to its final name. Times are written in UTC.
- **Alternatives considered:**
  - *A Delta table `ingestion_log` in the Tables area of `lh_bronze`.* It can be queried in SQL at once, also from the SQL analytics endpoint, and an ingestion control table is a common pattern. From a pure Python notebook it needs the `deltalake` library instead of Spark, the bronze lakehouse would hold a table next to its files, and idempotence needs a MERGE or a check before each insert.
- **Consequences:**
  - The manifest travels with its files: copying a date folder copies its lineage.
  - The SHA-256 is computed on the stream received, not read again from disk: reading 5 GB a second time would add minutes to every download. Two runs at the same time therefore must not write the same temporary file: each run names its temporary files with its own run id (`<name>.<run id>.part`). Two simultaneous runs still both download the file and the last manifest write wins; a lost entry is rebuilt by the next run. The pipeline of phase 9 should not run the same ingestion notebook twice at the same time.
  - The temporary file of a run that died stays in the folder, ignored; it can be deleted by hand.
  - Standard Python only (`json`, `hashlib`), no extra library.
  - The history of all downloads needs reading every manifest: it can be loaded into a table later, for example with the quality checks of phase 8.

## D19. Full files in bronze, sample taken in silver

- **Status:** accepted (step 4.1, 2026-12-15)
- **Context:** CLAUDE.md asks to develop on a small sample and to load the full subset only in phase 11, while step 4.3 downloads the four Open Library dumps (5.05 GB).
- **Decision:** bronze always holds the complete files, as published by the sources. The sample is taken when silver reads them; its size becomes a variable of `vl_literary` in phase 5.
- **Alternatives considered:**
  - *Download only part of each file during development* (for example the first megabytes). Faster downloads and no 5 GB confirmation until phase 11, but a truncated file is no longer the original: its SHA-256 matches no published file, a cut `.gz` fails at the end of the read, and bronze would have to be rebuilt in phase 11.
- **Consequences:**
  - Each file is downloaded once; moving to the full subset in phase 11 changes silver only.
  - The download of about 5 GB happens in phase 4, with explicit confirmation (step 4.3), and its duration is recorded in `docs/metrics.md`.

## D20. Date folder of the Gutenberg catalogue from its `Last-Modified`

- **Status:** accepted (step 4.2, 2026-12-15)
- **Context:** the date folder of Open Library comes from the redirect of its `_latest` URL. The Gutenberg catalogue has a fixed URL, so its date must come from somewhere else.
- **Decision:** the folder is the date, in UTC, of the `Last-Modified` header of `pg_catalog.csv.gz`, read with a `HEAD` request before the download. Without that header the notebook stops with an error instead of choosing a date.
- **Alternatives considered:**
  - *The date of the download.* Simple and independent of the headers, but every run on a new day would download the same catalogue again into a new folder: the check on existing files would not stop it, because the folder changes.
- **Consequences:**
  - The folder says when the data was published, as for Open Library, and a rerun with an unchanged catalogue downloads nothing.
  - If the catalogue changes between the `HEAD` and the download, the file lands in the folder of the older date; the manifest keeps its real `Last-Modified`.

## D21. One silver notebook per source

- **Status:** accepted (phase 5, 2026-12-15); amended by D33, which moves the staging copy of Open Library to its own notebook
- **Context:** phase 5 writes seven silver tables from two sources: `pg_books` and `pg_book_authors` from Project Gutenberg; works, authors, their bridge, ratings and reading log from Open Library. CLAUDE.md asks for one notebook per task.
- **Decision:** one notebook per source, `nb_silver_gutenberg` and `nb_silver_openlibrary`. Inside each notebook every table has its own function, so the code stays split by table.
- **Alternatives considered:**
  - *One notebook per table or group of tables* (for example works, authors, activity). Each notebook is short and can be rerun alone, and the dependencies are visible in the pipeline. With two sources it adds items to deploy and to order without teaching anything new, and the subset filter on works would have to be read back from a table already written by another notebook.
- **Consequences:**
  - A table and its bridge table are written in the same run, so they stay consistent with each other.
  - The pipeline of phase 9 runs two silver activities, which can run in parallel.
  - A failure halfway through `nb_silver_openlibrary` means rerunning the whole notebook; the result is still correct because every table is loaded with MERGE or a controlled overwrite.

## D22. Silver notebooks bound to `lh_silver`, bronze read through a OneLake path

- **Status:** accepted (phase 5, 2026-12-15)
- **Context:** a silver notebook reads the files of `lh_bronze` and writes the tables of `lh_silver`. Relative paths (`Files/...`, `Tables/...`) and table names without a lakehouse only work for the default lakehouse of the notebook, and the code may hold no workspace names or IDs.
- **Decision:** the default lakehouse of the silver notebooks is `lh_silver`, so tables are written with their schema only (`dbo.pg_books`). The bronze files are read with a OneLake path built at run time from IDs: `abfss://<workspace ID>@onelake.dfs.fabric.microsoft.com/<lh_bronze ID>/Files/...`. The workspace ID comes from `notebookutils.runtime.context` (`currentWorkspaceId`), the ID of `lh_bronze` from `notebookutils.lakehouse.get("lh_bronze", <workspace ID>)`. OneLake accepts the workspace and the item both as IDs or both as names, never mixed: the first run, with the workspace ID and `lh_bronze.Lakehouse`, failed with `400 FriendlyNameSupportDisabled`. IDs are preferred to names because a workspace name may contain spaces. A rule of `deploy/parameter.yml` replaces the ID of `lh_silver` written in the notebooks, as for `lh_bronze` (D13).
- **Alternatives considered:**
  - *Default lakehouse `lh_bronze`, tables written as `lh_silver.dbo.<table>`.* Relative paths to the bronze files and no new deployment rule, but a table name written without `lh_silver.` creates the table inside bronze, with no error, in the layer that must stay unchanged.
  - *A shortcut in `lh_silver` to the files of `lh_bronze`.* The files would look local to silver, but the shortcut is created in the interface and its target holds IDs: one more manual step on every new account.
- **Consequences:**
  - A silver notebook cannot write into bronze by mistake: a table name without a lakehouse always lands in `lh_silver`.
  - The path to bronze depends on the name `lh_bronze`, which the deployment keeps the same in every workspace; its ID is looked up at every run, so nothing is replaced at deployment for it.
  - Check 4 of `docs/setup.md` must also be run on a silver notebook, against the ID of `lh_silver`.

## D23. Record count of the Gutenberg catalogue checked only on the measured snapshot

- **Status:** accepted (step 5.1.2, 2026-12-15)
- **Context:** step 5.1.2 compares the records read with the 79,769 of `docs/dataset.md`, measured on the snapshot of 2026-11-08. The catalogue is updated by its source, so a new snapshot has a different count and that is normal.
- **Decision:** on the snapshot 2026-11-08, `nb_silver_gutenberg` stops with an error if it does not read 79,769 records. On any other snapshot it logs that the comparison does not apply and goes on.
- **Alternatives considered:**
  - *A warning in the log, and the run goes on.* It never blocks the pipeline, but a warning nobody reads is a silent error, and a wrong read would reach silver.
- **Consequences:**
  - On the same file, a different count can only mean a wrong read (for example a changed CSV option): it never reaches silver.
  - The expected count and its snapshot are constants of the notebook, tied to `docs/dataset.md`. They protect only that snapshot: general checks on every load belong to phase 8.

## D24. Values of the Gutenberg catalogue that do not convert: blocking for the key, counted for the other columns

- **Status:** accepted (step 5.1.3, 2026-12-16)
- **Context:** step 5.1.1 reads every column of the catalogue as text, and step 5.1.3 converts them to their types. With ANSI mode off, a Spark cast of a value that does not convert returns null without an error, so a bad value would disappear without notice unless it is counted.
- **Decision:** a value is counted as not converted when it is not empty before the cast and null after it. A missing or non-convertible `ebook_id` stops the run, because the key links the book to its authors and to Open Library. A non-convertible `issued` becomes null, the row is kept, and the count goes to the log.
- **Alternatives considered:**
  - *Stop the run on any value that does not convert.* Consistent with `FAILFAST` and D23, but one bad date, which neither the matching nor the report uses, would block the whole pipeline.
- **Consequences:**
  - The same split between blocking errors and warnings returns in the quality checks of phase 8, which may take these counts over.
  - A null `issued` in `pg_books` means either an empty or a malformed value in the source: the log of the run tells them apart.

## D25. `pg_books` written with an overwrite until the incremental load

- **Status:** accepted (step 5.1.3, 2026-12-16); superseded in step 5.3.1, where both Gutenberg tables are loaded with a MERGE (D38, D39, D41)
- **Context:** step 5.1.3 produces the typed Gutenberg books, but the incremental MERGE only comes with step 5.3.1. Until then the notebook must still be rerunnable without duplicates (idempotence).
- **Decision:** `nb_silver_gutenberg` writes `dbo.pg_books` in `lh_silver` as a Delta table with `mode("overwrite")`, without `overwriteSchema`. Step 5.3.1 replaces the overwrite with a MERGE on `ebook_id`.
- **Alternatives considered:**
  - *Write nothing until step 5.1.4, then both tables together.* One write logic for both tables, but step 5.1.3 could only be verified through the log, and a type error would surface together with the problems of the author normalisation.
- **Consequences:**
  - A rerun replaces the table instead of appending: no duplicates. The previous versions stay in the Delta log, so a wrong overwrite can be undone with time travel until the old files are vacuumed.
  - Without `overwriteSchema`, a change of columns or types makes the write fail instead of silently replacing the schema: during development a changed schema needs the table to be dropped first, with the confirmation of the owner.
  - The overwrite rewrites the whole table at every run: fine for about 80,000 rows, and the reason why the MERGE of step 5.3.1 exists.
  - `dbo.pg_book_authors`, added in step 5.1.4, is written the same way, after `pg_books`. If its write fails, the two tables are out of step until a rerun rewrites both.

## D26. Gutenberg contributors kept with their role

- **Status:** accepted (step 5.1.4, 2026-12-16)
- **Context:** the `Authors` field of the Gutenberg catalogue lists every contributor of a book. On the snapshot 2026-11-08, 29,815 of the 109,121 entries of the `Text` records end with a role in square brackets: Illustrator 10,078, Translator 7,265, Editor 7,171, then about 25 rarer roles, among them ambiguous ones (`Contributor`, `Dubious author`, `Unknown role`) and two spellings of one role (`pseudonym`, `pseud.`).
- **Decision:** `pg_book_authors` keeps every entry, with a `role` column: the text in the final square brackets, null when there is none (an author). `pseud.` is written as `pseudonym`; the other roles are kept as the source writes them.
- **Alternatives considered:**
  - *Keep only the entries without a role, counting the discarded ones per role.* The table would already be the author list the matching needs, but 27% of the entries would be lost, and the ambiguous roles would have to be decided before knowing how they behave in the matching.
- **Consequences:**
  - Silver stays faithful to the source; the filter on authors is applied where it is needed (phase 6, gold), and can change without reading bronze again.
  - Every query on `pg_book_authors` that means "authors" must filter on `role is null`: the matching of phase 6 must say which roles it uses.

## D27. Gutenberg life dates: every stated year, with the source text kept

- **Status:** accepted (step 5.1.4, 2026-12-16)
- **Context:** the life dates of the `Authors` field have many forms. On the snapshot 2026-11-08, 86,055 of the 109,121 entries of the `Text` records have the plain form `1743-1826`; the others include open ranges (`1585?-`, `-1204?`), uncertain years (`1842-1914?`), years before the common era (`385 BCE-323 BCE`), periods of activity (`active 1909-1917`) and centuries (`active 12th century`).
- **Decision:** `birth_year` and `death_year` take every year the source states as a birth or a death: the `?` is dropped, `BCE` makes the year negative, a missing side of an open range is null. A period of activity, a century or a single year without a dash gives no year. The text of the dates is kept as written in `life_dates`.
- **Alternatives considered:**
  - *Certain years only: a year with `?` becomes null.* The numeric columns would only hold sure values, but about 2,000 entries would lose at least one year, mostly ancient authors, the hardest to match.
- **Consequences:**
  - In the matching of phase 6 the years separate namesakes far apart in time; they are not compared exactly.
  - Whether a year was uncertain is read from `life_dates`, not from the numeric columns.
  - Negative years for BCE must be checked against the convention of Open Library in step 5.2.3.
  - A last part of an entry with digits that matches no known form of dates stays in the name, and the run counts it with a warning: a new form of dates in the source shows up in the log.

## D28. Delta copy of the Open Library dumps in the schema `staging` of `lh_silver`

- **Status:** accepted (step 5.2.1, 2026-12-16)
- **Context:** gzip files cannot be split, so Spark reads each Open Library dump with a single task: about 4.1 GB compressed for the works. The later steps of phase 5 read the same data many times, so step 5.2.1 saves a Delta copy, which can be read in parallel. The copy holds raw rows, not clean data.
- **Decision:** `nb_silver_openlibrary` writes the copy in the schema `staging` of `lh_silver`, its default lakehouse (D22). The clean tables stay in `dbo`.
- **Alternatives considered:**
  - *Tables in the Tables area of `lh_bronze`.* Raw data stays in the raw layer, the most common layout of medallion tutorials, and silver holds only clean tables. But the silver notebook would have to write into bronze, which D22 makes impossible by mistake, every overwrite of bronze needs the confirmation of the owner (CLAUDE.md), and bronze would hold tables next to its files, which D18 already ruled out for the manifest.
- **Consequences:**
  - Bronze keeps only the original files, never changed after the ingestion; each notebook writes only into its own lakehouse.
  - The SQL analytics endpoint of `lh_silver` shows the staging tables too: they must stay out of the semantic model and of gold, and `docs/data-model.md` says so.
  - The copy is an optimisation of reading, not a layer: it can be rebuilt at any time from bronze.

## D29. Staging holds the complete dumps; the sample is read from staging

- **Status:** accepted (step 5.2.1, 2026-12-16)
- **Context:** D19 keeps complete files in bronze and takes the development sample in silver, without saying where. A random sample of a gzip file still needs the whole file decompressed, on a single task; the first rows of a dump are not a random sample (`docs/dataset.md`).
- **Decision:** step 5.2.1 copies each dump to `staging` completely. The sample is taken by the later steps of phase 5 when they read `staging`.
- **Alternatives considered:**
  - *Only the sample in `staging`.* Smaller tables and faster writes during development, but the whole file is decompressed anyway, again at every change of the sample, and `staging` must be rebuilt in phase 11.
- **Consequences:**
  - The slow read on a single task happens once per snapshot, and its duration and capacity use are measured once.
  - Phase 11 does not change `staging`: only the sample size of the later steps changes.
  - The staging tables are large: their size on OneLake is measured and recorded in `docs/metrics.md`.

## D30. Partitions of the staging copy proportional to the compressed size

- **Status:** accepted (step 5.2.1, 2026-12-16)
- **Context:** after reading a gzip file the data is in a single partition. The number of partitions given to `repartition` sets how many tasks write the Delta copy and how many files the table gets: each partition writes at least one file. The four dumps go from 9.5 MB (ratings) to 4.1 GB (works), and many small files slow every later read.
- **Decision:** each dump is repartitioned into one partition per 128 MB of compressed file, at least one: about 31 for the works, 6 for the authors, 1 for the reading log and 1 for the ratings. The 128 MB are a constant of `nb_silver_openlibrary`, not a variable of `vl_literary`, because they do not change between environments (D8).
- **Alternatives considered:**
  - *The same number for every dump, equal to the cores of the session* (`spark.sparkContext.defaultParallelism`). Simple, and it follows the size of the Spark pool, but the small dumps would be split into many tiny files, and the works could still get a few very large ones.
- **Consequences:**
  - The files of a table have a similar size, and the small dumps are not split into tiny files.
  - 128 MB was a starting value, kept after the first run (2026-12-16, `docs/metrics.md`): one file per partition, since optimize write was not active, and the Delta copy is about twice the gzip file, so works and authors got files of about 270 to 300 MB.

## D31. Open Library sample taken with a hash of the work key

- **Status:** accepted (step 5.2.2, 2026-12-16)
- **Context:** D29 takes the development sample when the later steps of phase 5 read `staging`. The four dumps are linked: authors through the works, ratings and reading log through the work key. Step 5.3.3 tests the incremental MERGE with two snapshots, which needs the same works in the sample of both.
- **Decision:** a work is in the sample when a built-in Spark hash of its key, taken modulo a fixed number of buckets, falls under a threshold set by the sample fraction. Authors, ratings and reading log are not sampled on their own: they are kept with a semi-join on the sampled works. The fraction is a variable of `vl_literary` (D19).
- **Alternatives considered:**
  - *`DataFrame.sample(fraction, seed)` on each table.* One line of code and the method of most tutorials, but each dump is sampled independently, so most authors of the sampled works and most ratings would be missing and the bridge table would hold orphan keys; a new snapshot gives other rows for the same seed, so the MERGE test would see mostly inserts and deletes instead of updates.
- **Consequences:**
  - The sample keeps referential integrity between works, authors, ratings and reading log.
  - The same work stays in the sample across snapshots and reruns, so step 5.3.3 tests real updates and step 5.4 gets the same counts.
  - Authors can be sampled only after the author keys are extracted from the works, so the order of the steps matters.
  - A small fraction also limits the matches with Gutenberg in phase 6: the fraction must leave enough linked books to evaluate the entity resolution.

## D32. Unreadable Open Library records in a quarantine table

- **Status:** accepted (step 5.2.2, 2026-12-16)
- **Context:** step 5.2.2 extracts the fields of the Open Library JSON with an explicit schema. In the default `PERMISSIVE` mode `from_json` does not fail on a malformed line: it returns nulls. A record is unreadable when its JSON cannot be parsed or its key is missing. The roadmap asks to set these records aside instead of losing them. `badRecordsPath`, which does this automatically, is a Databricks option and is not available in Fabric.
- **Decision:** unreadable records go to a quarantine table in the schema `staging` of `lh_silver`, with the fields of the original line as text, the dump it comes from, the reason and the snapshot date. The clean tables hold only readable records.
- **Alternatives considered:**
  - *Keep every record in the clean table with a validity flag and the raw line.* One table and one write, and no record leaves the table, but every later reader (bridge, subset, gold) must remember to filter on the flag, and a reader that forgets lets empty rows into the model.
- **Consequences:**
  - The notebook splits each parsed DataFrame into readable and unreadable rows, so the parsed data is cached to avoid reading `staging` twice.
  - The rejected counts for `docs/metrics.md` come from a query on the quarantine table, and the quality checks of phase 8 can read it.
  - Like the other staging tables, the quarantine table stays out of gold and of the semantic model (D28).

## D33. Staging copy of Open Library in its own notebook, `nb_staging_openlibrary`

- **Status:** accepted (step 5.2.2, 2026-12-16); amends D21
- **Context:** step 5.2.1 put the copy of the dumps to `staging` in `nb_silver_openlibrary` (D28). The copy takes about 8 minutes and changes only once a month, with the snapshot, while the cleaning steps of 5.2 are rerun many times during development. CLAUDE.md asks for one notebook per task.
- **Decision:** `nb_staging_openlibrary` copies the dumps to `staging`, with the same rules (D28 to D30); `nb_silver_openlibrary` only reads `staging` and cleans it. Every staging row carries its snapshot date in the column `snapshot`, written with the data, and `nb_silver_openlibrary` stops if the staging tables do not all come from one snapshot.
- **Alternatives considered:**
  - *One notebook that skips the copy when `staging` already holds the snapshot of bronze.* One item, which works alone, but it mixes two tasks, the skip is a hidden state (a forced copy needs a parameter), and the notebook grows longer to explain.
- **Consequences:**
  - The copy runs once per snapshot; a rerun of the cleaning does not decompress the gzip files again.
  - The pipeline of phase 9 runs `nb_staging_openlibrary` before `nb_silver_openlibrary`, so the order is visible.
  - The rules of D28 and D30 now apply to `nb_staging_openlibrary`. Its tables are rewritten with their schema (`overwriteSchema`): `staging` is a copy that can be rebuilt from bronze, and its columns come from the code.
  - The snapshot travels with the data, so the quarantine table (D32) and the MERGE of step 5.3.1 know which dump they read without looking at bronze. A table property would not have been written in the same transaction as the data.

## D34. Open Library free-text dates: the first year of 3 or 4 digits, with the source text kept

- **Status:** accepted (step 5.2.3, 2026-12-16); amended by D47, which removes the ordinal from the signs of a century
- **Context:** `first_publish_date`, `birth_date` and `death_date` are free text. Profiled on the 1% sample of step 5.2.2 by replacing digits with `9` and letters with `a`: `first_publish_date` has 4 forms (`2007`, `October 1991`, `July 17, 2002`, `October 9, 1998`), all ending with a year of 4 digits; `birth_date` has 229 forms and `death_date` 193. About 90% of the author dates are a plain year; the rest are full dates in many formats (`29 Jun 1929`, `1915-07-13`, `16. Mai 1936`), uncertain years (`1577?`, `ca. 870`, `1927 or 1928`), eras (`620 BC`, `130 A.D.`), periods of activity and centuries (`fl. 1549`, `18th cent.`) and noise (`,`, `)`, `[from old catalog]`).
- **Decision:** the year is the first standalone number of 3 or 4 digits, extracted with `regexp_extract`. `BC`, `B.C.` or `BCE` make it negative; a period of activity or a century (`fl.`, `active`, `cent`, an ordinal such as `18th`) gives no year; a year after the year of the snapshot gives no year. Uncertain years are kept. The source text is kept next to the year, and the values without a year are counted per reason in the log.
- **Alternatives considered:**
  - *A list of date formats tried in order* (`coalesce` of `try_to_date` with `yyyy`, `d MMM yyyy`, `MMMM d, yyyy`, `yyyy-MM-dd` and others). Every accepted value would be a valid date, but it needs dozens of formats, month names in other languages, and a regular expression anyway for `1577?`, `ca. 870` and `620 BC`, which are not dates; the model only needs the year.
- **Consequences:**
  - The rule is the one of the Gutenberg life dates (D27), so the years of the two sources can be compared in phase 6. Open Library writes eras as text (`620 BC`), so both sources use negative years before the common era, as D27 asked to check.
  - A day or a month has at most 2 digits, so it is never taken for the year; a year of 1 or 2 digits (`63`, `19`) gives no year, which loses a few ancient dates instead of inventing wrong ones.
  - With two years (`1927 or 1928`, `1880 or 81`) the first one is kept; the text shows the doubt.
  - The date itself is not validated: `1915-13-45` would give 1915.
  - A new form of date in the source shows up in the log as texts without a year.

## D35. Open Library bridge: author keys not found among the authors are kept

- **Status:** accepted (step 5.2.4, 2026-12-16)
- **Context:** the bridge `ol_work_authors` turns the array of author keys of each work into one row per pair. In the 1% sample of step 5.2.2 the works name 385,269 distinct author keys, and 40 of them are not in the authors dump at all, not even as redirects. 482 works also have an author entry without a key, which has nothing to link.
- **Decision:** the pairs with an author key not found among the authors stay in the bridge and are counted in the log; gold links them to the "Unknown" author of step 7.4. Entries without a key are dropped and counted, and a pair named twice by the same work gives one row.
- **Alternatives considered:**
  - *Drop the pairs whose author is missing.* Every key of the bridge would exist in `ol_authors` and every join would be safe, but silver would no longer say what the source says (a work with two authors would show one), and the "Unknown" row of gold would have nothing to catch for authors.
- **Consequences:**
  - Silver stays faithful to the source; if a later dump holds the author, the pair links by itself.
  - An inner join between the bridge and `ol_authors` loses these pairs silently: queries use a left join, and the check of facts without a dimension in phase 8 (step 8.2) counts them.

## D36. Open Library events: invalid rows discarded and counted, events of missing works kept

- **Status:** accepted (step 5.2.5, 2026-12-16); amended by D37: the subset filter drops the events of missing works
- **Context:** ratings and reading log are sampled with the hash of the work key (D31). Profiled on the 1% sample of the dump of 2026-11-30: 11,376 ratings, all between 1 and 5, and 144,207 reading log entries, all on the four shelves of the source; every date is `yyyy-MM-dd` and not after the snapshot, every work key has the form `/works/OL…W`. 116 ratings (1.0%, 63 works) and 1,303 reading log entries (0.9%, 311 works) name a work of the sample that is not in the works dump, like the 40 missing authors of D35.
- **Decision:** events whose work is missing stay in silver and are counted; gold links them to the "Unknown" work of step 7.4. A row with a missing work key, a rating outside 1 to 5, a shelf outside the four of the source, or a date that does not convert or is after the snapshot is discarded and counted with a warning: an event without a valid value is not an event, so the value is not set to null as in D24. Identical rows are kept (D3).
- **Alternatives considered:**
  - *Drop the events of missing works with a semi-join on the works.* Every event would have its work in silver and every join would be safe, but the same case as D35 would get the opposite rule, the totals of the report would no longer be those of the source, and the "Unknown" row of gold would have nothing to catch for the facts.
- **Consequences:**
  - The same rule holds for every key that the source names but does not describe: authors (D35) and works.
  - Queries from the facts to the works use a left join, or the "Unknown" row must exist before the facts are loaded; step 8.2 counts the facts without a dimension.
  - Invalid rows are zero on the current dump: the checks guard against a later dump, and a new kind of bad value shows up in the log.

## D37. Open Library fiction subject: whole words, with exclusions, applied to works only

- **Status:** accepted (step 5.2.6, 2026-12-16); the exclusion of the criticism is narrowed by D102
- **Context:** D2 selects the works with a year from 1800 to 1930 and at least one fiction subject, and leaves the exact rule to the real values. Subjects are free text: genre values (`fiction`, `juvenile fiction`) and a long tail in the form `<topic>, fiction` or `<topic> -- fiction`. A profiling of the 1% sample (`docs/metrics.md`) with the broad pattern `fiction|novel|stories|tales|romance` caught 135 works in the period, but also false matches inside words (`regimental histories`, `cucurbitales`), subjects about writers or languages (`american novelists`, `romance literature`), and `history and criticism` as a separate subject of the same work.
- **Decision:** a subject is a fiction subject when it contains `fiction`, `novel`, `novels`, `stories` or `tales` as a whole word (`\b` boundaries, case ignored) and does not contain `nonfiction`, `non-fiction`, `non fiction` or `novelist(s)`. A work is in the subset when its year is in the period, it has at least one fiction subject, and none of its subjects contains `history and criticism` or `criticism and interpretation`. The first rule that excludes a work is its reason, counted in the log. Authors, bridge pairs and events follow the works (`docs/dataset.md`): only the authors named by the works of the subset, the pairs and the events of those works.
- **Alternatives considered:**
  - *An exact list of subject values.* Every value is chosen by hand and nothing unexpected gets in, but the long tail `<topic>, fiction` is lost, the list must be kept up to date by hand, and a new dump brings new values.
  - *Keep `romance` in the pattern.* It catches `romance literature` (Romance languages) and Spanish subjects; `fiction, romance, general` is caught by `fiction` anyway.
- **Consequences:**
  - The exclusion on the whole work is the only way to see criticism about fiction, because Open Library splits the subdivision into a subject of its own; an annotated edition of a novel with `criticism and interpretation` is lost too, and the log counts these works.
  - The events of works missing from the works dump (D36) are dropped by the filter: without a year and subjects nothing says that the work is in the subset. D36 still holds before the filter, and the "Unknown" work of gold stays as a guard. The pairs of subset works whose author is missing (D35) are kept.
  - The most frequent fiction subjects of the subset are logged at every run, so a new value that the rule catches by mistake shows up in the log.

## D38. Silver MERGE written with the Delta Lake Python API

- **Status:** accepted (step 5.3.1, 2026-12-16)
- **Context:** step 5.3.1 loads `ol_works`, `ol_authors` and `pg_books` with a MERGE on the source key. Delta tables in a Fabric notebook can be merged in two ways, and both appear in the DP-700 exam.
- **Decision:** the MERGE is written with the `DeltaTable` Python API (`DeltaTable.forName(...).merge(...).whenMatchedUpdate(...).whenNotMatchedInsertAll().execute()`), applied directly to the deduplicated DataFrame.
- **Alternatives considered:**
  - *Spark SQL `MERGE INTO` on a temporary view.* The syntax is close to the T-SQL `MERGE` of the gold Warehouse (D6), so one form would explain two layers, but it needs a temporary view, the statement is a string built inside Python and harder to parametrise, and the rest of the notebooks use the DataFrame API.
- **Consequences:**
  - The notebooks stay in one style, the DataFrame API, from reading to writing.
  - The merge and update conditions are SQL strings checked only at run time: a wrong column name fails when the cell runs, not before.
  - The gold layer will use the T-SQL `MERGE` (phase 7): the clauses are the same (`WHEN MATCHED`, `WHEN NOT MATCHED`, `WHEN NOT MATCHED BY SOURCE`), only the syntax changes.

## D39. Bridge tables loaded with a full MERGE that deletes the pairs no longer in the source

- **Status:** accepted (step 5.3.1, 2026-12-16)
- **Context:** `ol_work_authors` has only its key (`work_key`, `author_key`); `pg_book_authors` has its key (`ebook_id`, `author_position`) and its own columns. A MERGE that only inserts new pairs keeps a pair that the source no longer names (a work going from authors A and B to A alone keeps the pair with B). Every dump is a complete snapshot, and Project Gutenberg has no revision to tell which books changed.
- **Decision:** each bridge table is loaded with one MERGE of the whole bridge of the subset on its full key, with the Delta Python API (D38): `whenMatchedUpdateAll` (needed only by the columns of `pg_book_authors`), `whenNotMatchedInsertAll` and `whenNotMatchedBySourceDelete`.
- **Alternatives considered:**
  - *Replace the rows of the changed parents.* The keys of new works or works with a higher revision are computed before the parent MERGE, their pairs are deleted and their new pairs inserted. It touches only the changed works and scales with the changes, but it needs two writes and an order: if the run stops after the parent MERGE, the rerun sees no changed works and the bridge stays stale. Project Gutenberg would still need a change marker.
- **Consequences:**
  - One transaction per bridge, independent of revisions and of the order of the writes: a rerun after a failure repairs the bridge.
  - The whole bridge is compared at every run: negligible on the subset, to be measured on the full volume in phase 11.
  - The delete also removes the pairs of parents that disappear from the dump, which anticipates step 5.3.2 for the bridges. If step 5.3.2 keeps the disappeared parents, the delete condition must be restricted, and it can only refer to the columns of the target.
  - The table of `docs/data-model.md` changes: the bridges no longer follow their parent record.

## D40. Null revision in the MERGE: the new dump wins

- **Status:** accepted (step 5.3.1, 2026-12-16); amended by D46, which also updates a row with the same revision when a column differs
- **Context:** `ol_works` and `ol_authors` are updated only when the source has a higher revision (step 5.3.1). `revision` is typed with `try_cast` and can be null (D24); on the 1% sample of the dump of 2026-11-30 every revision converted (`docs/metrics.md`, step 5.2.2), so the null case only guards against a later dump. In SQL `NULL > 5` is `NULL`, which the MERGE treats as false: without an explicit rule, three-valued logic decides.
- **Decision:** the update condition is `s.revision > t.revision OR s.revision IS NULL OR t.revision IS NULL`. Before the MERGE the source keeps one row per key with `row_number()` ordered by `revision DESC NULLS LAST`, then `last_modified DESC`, so a row with a known revision wins over one without.
- **Alternatives considered:**
  - *Strict rule, `s.revision > t.revision` only.* The simplest condition, and a rerun always writes zero rows, but a record with a null revision is inserted once and never updated again, and no check reports it.
- **Consequences:**
  - A record never stays frozen: with an unknown revision, silver takes the values of the latest snapshot.
  - Records with a null revision are rewritten at every run: the result does not change (the load stays idempotent), but the MERGE metrics show updates on a rerun. With zero null revisions today, a rerun updates zero rows.

## D41. Gutenberg change marker: column-by-column comparison with null-safe equality

- **Status:** accepted (step 5.3.1, 2026-12-16)
- **Context:** the Gutenberg catalogue has no revision and no modification date per row, so the MERGE of `pg_books` must tell a changed book from its values. The same rule is needed by the `whenMatchedUpdate` clause of `pg_book_authors` (D39): without a condition, every matched row would be rewritten at every run, an overwrite in disguise (D25).
- **Decision:** a matched row is updated when at least one non-key column differs, with Spark's null-safe equality: `NOT (s.c1 <=> t.c1 AND s.c2 <=> t.c2 AND ...)`. The condition is generated in Python from the list of non-key columns, so a new column is not forgotten. `ol_work_authors` has no non-key column and needs no update clause.
- **Alternatives considered:**
  - *A row hash stored in silver* (`sha2(concat_ws(...), 256)`), compared in the MERGE. The classic data warehouse pattern (SCD, Data Vault), one comparison for any number of columns, but a technical column in silver and in the model, and `concat_ws` skips nulls, so different rows can give the same hash unless nulls are replaced by a marker.
- **Consequences:**
  - A rerun on the same catalogue updates zero rows; with `=` instead of `<=>`, every row with a null column would count as changed and be rewritten at every run.
  - The condition grows with the number of columns: fine for the few columns of the Gutenberg tables, a row hash would suit a wide table better.

## D42. Records that disappear from the snapshot: hard delete

- **Status:** accepted (step 5.3.2, 2026-12-16)
- **Context:** after step 5.3.1, `ol_works`, `ol_authors` and `pg_books` insert and update but never delete, while the bridges already delete their missing pairs (D39) and ratings and reading log are rewritten from every dump (D3). A record can disappear for three reasons, all the same case for the MERGE (`WHEN NOT MATCHED BY SOURCE`): the source removed or merged it, it left the subset (a subject or a year changed), or it left the sample (`openlibrary_sample_percent` changed). `docs/requirements.md` asks no question about the history of deletions.
- **Decision:** the MERGE of `ol_works`, `ol_authors` and `pg_books` deletes the rows that the source no longer holds (`whenNotMatchedBySourceDelete`), like the bridges. Silver mirrors the latest snapshot of the subset. A MERGE that deletes stops the run when its source is empty, because it would empty the table.
- **Alternatives considered:**
  - *Soft delete*: an `is_deleted` flag and the snapshot of the disappearance, set with `whenNotMatchedBySourceUpdate`. The history of deletions can be queried in silver even after `VACUUM`, and gold could keep its surrogate keys stable, but two more columns enter the model, every query and gold must filter the flag, a record that comes back must reset it, the delete of the bridges must be restricted (D39), and the kept works would have no events anyway (D3).
- **Consequences:**
  - One rule for the whole silver layer: the tables say what the source says now.
  - The history stays in the Delta log: a deleted row can be read with time travel until `VACUUM` removes the old files (7 days of retention by default).
  - Whether a gold dimension keeps the row of a record deleted in silver, to keep its surrogate key, is decided by the T-SQL MERGE of phase 7.
  - A change of `openlibrary_sample_percent` or of the subset rules deletes the works that leave the sample or the subset, with their authors and pairs.
  - The guard on an empty source protects against a wrong run (for example an empty staging table) that would otherwise delete every row; a real dump with zero records in the subset would stop too, and is investigated by hand.

## D43. MERGE test on a synthetic second snapshot, declared as such

- **Status:** accepted (step 5.3.3, 2026-12-16)
- **Context:** step 5.3.3 tests the MERGE of steps 5.3.1 and 5.3.2 (D38 to D42) on real changes. Past Open Library dumps are on archive.org (about 5 GB more to download), the dump of the end of December should arrive in early January, and Project Gutenberg has no past snapshot (`docs/dataset.md`). Ingestion and staging always read the most recent date folder.
- **Decision:** a test notebook builds a second snapshot by hand from the current one, with chosen changes that cover every rule (a new work, higher, lower and null revisions, works removed, an author removed from a work, Gutenberg rows unchanged, changed and with a column turned null), runs the MERGE and checks that the Delta metrics are exactly the expected ones. The data is declared as synthetic in the notebook and in `docs/metrics.md`.
- **Alternatives considered:**
  - *Two real Open Library dumps.* Real changes on real data, but the expected numbers are unknown, so the test only checks that the counts are plausible; the edge cases (lower or null revision) probably do not appear; staging would need a way to read a snapshot that is not the latest; Gutenberg would stay untested; and an earlier dump means about 5 GB more.
- **Consequences:**
  - The test is deterministic and can be rerun in seconds, also after a change of the MERGE code.
  - A test notebook enters the repository, and `merge_table` must be reused without copying it.
  - The first real new dump (expected in January, loaded by the pipeline of phase 9) is recorded in `docs/metrics.md` as the check on real changes.

## D44. The MERGE test runs on copies in the schema `test` of `lh_silver`

- **Status:** accepted (step 5.3.3, 2026-12-16)
- **Context:** the test of D43 needs a first snapshot to merge the synthetic second one into. It can use the `dbo` tables themselves and undo the change, or copies.
- **Decision:** the test notebook copies the `dbo` tables it needs into the schema `test` of `lh_silver` (first snapshot, real rows), builds the second snapshot from them, runs the MERGE on the copies and reads the metrics from their Delta history. It recreates the copies at every run and drops them at the end; it only ever drops tables of the schema `test`.
- **Alternatives considered:**
  - *Run the MERGE on the `dbo` tables, then `RESTORE TABLE ... TO VERSION AS OF` the version noted before the test.* It tests the real tables and shows `RESTORE` and time travel, but silver holds synthetic rows while the test runs, a test that stops before the restore leaves silver dirty until it is restored by hand, and every run adds test versions to the history of `dbo`.
- **Consequences:**
  - `dbo` is never touched: a failed test leaves silver clean, and the test can be rerun at any time.
  - The test checks `merge_table` on copies; the function is the same one that loads `dbo`.
  - The schema `test` exists only while the test runs, or after a failed run until the next one.

## D45. Shared silver code in a notebook included with `%run`, `nb_silver_common`

- **Status:** accepted (step 5.3.3, 2026-12-16); extended in the review of phase 5 (2026-12-17): `nb_staging_openlibrary` includes it too, and the helpers repeated in several notebooks (`bronze_path`, `latest_date_folder`, `staging_table` and their constants) moved there
- **Context:** after step 5.3.1, `merge_table` exists in two almost equal copies, one in each silver notebook, and the test of D43 must run the same function, not a third copy.
- **Decision:** the functions shared by the silver notebooks (`get_logger`, `merge_table`, `changed_condition`, `latest_revision` and the condition `NEWER_REVISION`) live in `nb_silver_common`, as D17 does for bronze. `nb_silver_gutenberg`, `nb_silver_openlibrary` and the test notebook include it with `%run nb_silver_common`. `merge_table` takes the update condition as a parameter: Open Library passes `NEWER_REVISION` (D40), Gutenberg passes `changed_condition` of its non-key columns (D41). It returns the counts of the MERGE, so the test can compare them.
- **Alternatives considered:**
  - *A Python wheel installed in a Fabric Environment.* Versioned, testable outside Fabric and reusable across workspaces, and Environments appear in job postings and in DP-700, but it adds an item to create, deploy and publish (minutes per publish), sessions with custom libraries start more slowly than the starter pool, and every change of a function means building and publishing the wheel again: much weight for four functions.
- **Consequences:**
  - One definition: the test runs the code that loads `dbo`.
  - The silver notebooks depend on the name `nb_silver_common`, deployed to the same workspace; as in D17, it needs no default lakehouse.
  - The two silver notebooks change after they were verified: rerunning them with unchanged counts is the check of the refactor, and of step 5.4.
  - With more shared code, the natural next step is a wheel in an Environment.

## D46. Open Library MERGE also updates a row with the same revision when a column differs

- **Status:** accepted (review of phase 5, 2026-12-17); amends D40
- **Context:** `ol_works` and `ol_authors` hold columns that silver computes, not the source: `first_publish_year`, `birth_year` and `death_year` (D34). With the update condition of D40, a matched row changes only when the source revision is higher or null. When a rule of silver changes (for example the year rule), the rows already in `dbo` keep the same revision, so the MERGE skips them: the log reports no new version and the table keeps the values of the old rule, with no error. Gutenberg does not have this gap, because it compares every column with `<=>` (D41). Found in the review of the phase 5 code.
- **Decision:** the update condition of Open Library is the condition of D40, or the same revision with at least one column different under the null-safe equality `<=>`: `(s.revision > t.revision OR s.revision IS NULL OR t.revision IS NULL) OR (s.revision = t.revision AND NOT (s.c1 <=> t.c1 AND ...))`, over every column except the key and the revision. It is built by `revision_condition` in `nb_silver_common`.
- **Alternatives considered:**
  - *Rebuild `dbo` by hand after every change of a rule.* The condition of D40 stays as it is and the code stays simpler, but emptying the tables needs the confirmation of the owner every time, it is a manual step that is easy to forget, and nothing in the run says that it was forgotten.
- **Consequences:**
  - A rule change reaches `dbo` with the next run: the MERGE metrics show updates without a new dump, which is the expected sign of the change.
  - A lower revision is still never applied, whatever its columns: an older dump cannot overwrite a newer record.
  - A rerun with the same rules and the same snapshot still updates zero rows (only the null revisions of D40), so the load stays idempotent.
  - The same columns are compared at every run: one more comparison per matched row, negligible for the subset and to be measured in phase 11.

## D47. Ordinals are not a sign of a century in the Open Library year rule

- **Status:** accepted (review of phase 5, 2026-12-17); amends D34
- **Context:** D34 gives no year to a period of activity or a century, and recognised a century also by an ordinal number (`18th`). The review of phase 5 found that the ordinal also matches days: `9th April 1893` gave no year. Measured on the 1% sample of the dump of 2026-11-30 (`docs/metrics.md`): the ordinal alone excluded 0 values of `first_publish_date`, 15 of `birth_date` and 6 of `death_date`; 19 of them were dates with a year of 4 digits (13 births, 6 deaths), the other 2 were centuries without the word `century` (`4th`, `8th B.C.`).
- **Decision:** the ordinal is removed from the rule. A century is still recognised by `cent` (`18th century`, `18th cent.`). A century written as an ordinal alone has 1 or 2 digits, so the rule of the year (3 or 4 digits) gives it no year anyway.
- **Alternatives considered:**
  - *Treat the ordinal as a century only when the text holds no number of 3 or 4 digits.* The same years in the tables, and `4th` and `8th B.C.` stay counted as centuries in the log, but the rule needs one more condition to explain, for two lines of log.
- **Consequences:**
  - 19 years come back on the 1% sample, about a hundred times as many on the full dump (phase 11).
  - In the log of the year rule, a century written as an ordinal alone is counted as `no_year` instead of `activity_or_century`.
  - With D46, rows already in `dbo` with one of these dates get the year at the next run, without a new dump.

## D48. MERGE counts read from the MERGE commit, not from the last commit

- **Status:** accepted (review of phase 5, 2026-12-17)
- **Context:** `merge_table` of `nb_silver_common` (D45) reads the counts of the MERGE (inserted, updated, deleted) from the Delta history. It read the last commit of the table (`history(1)`) and took it for the MERGE. A commit that Delta writes right after the MERGE, such as an `OPTIMIZE` of auto compaction, would be read instead: it has no MERGE metrics, so the function would report 0 inserted, 0 updated and 0 deleted for a MERGE that changed rows, and the test of D43 would fail without a clear reason. Auto compaction is not enabled today; it is a setting to evaluate in phase 11. Found in the review of the phase 5 code.
- **Decision:** after the MERGE, `merge_table` reads the history from the version read before the MERGE and takes the most recent commit with `operation = MERGE`. No such commit means that the MERGE changed no row.
- **Alternatives considered:**
  - *Keep `history(1)` and stop the run when its operation is not `MERGE`.* Almost no code to change and never a wrong count in silence, but with auto compaction enabled every load that writes would stop, and the fix would still be needed.
- **Consequences:**
  - The counts stay right if a later setting adds commits after the MERGE.
  - With two writers merging into the same table at the same time, the counts of the other MERGE could be read: each silver table has one writer, the notebook that loads it, and the pipeline of phase 9 must keep it so.
  - `history()` reads the whole commit history of the table: small for these tables; to be measured in phase 11.

## D49. Open Library works and authors reduced to one row per key as soon as they are read

- **Status:** accepted (review of phase 5, 2026-12-17)
- **Context:** `latest_revision` keeps one row per key, the highest revision (D40). It ran only in the load cell, after the bridge and the subset filter had been built from every copy of a work. If a dump held two copies of a work with different authors or subjects, the bridge would join the authors of both copies and the subset would judge the older copy too, while `ol_works` kept only the newer one. Found in the review of the phase 5 code; on the dump of 2026-11-30 the load cell logged one row per key for the subset, so the case did not occur there.
- **Decision:** `latest_revision` runs on works and authors right after they are parsed, in step 5.2.2. Every later step (years, bridge, events, subset, MERGE) reads one row per key.
- **Alternatives considered:**
  - *Deduplicate the bridge on its own, keeping the pairs of the newest copy of each work.* The rest of the notebook stays as it is, but the subset filter would still judge the older copies, and the same rule would live in two places.
- **Consequences:**
  - The bridge, the subset and `ol_works` always describe the same revision of a work.
  - The counts of step 5.2.2 and later are taken after the deduplication; with one row per key in the dump they do not change.
  - The window of `latest_revision` now runs on the whole sample, not only on the subset: a shuffle on the work key, to be measured in phase 11.

## D50. Only the Gutenberg entries without a role count as authors in the matching

- **Status:** accepted (phase 6, before step 6.1, 2026-12-17)
- **Context:** `pg_book_authors` keeps every contributor with its role (D26), and the matching with Open Library must say which roles it uses. A profiling of `dbo.pg_book_authors` on the snapshot 2026-11-08 (`docs/metrics.md`) found 79,306 entries without a role in 75,649 books, and 2,869 of the 78,518 books with no entry without a role. The roles that could still name the author are rare: `Dubious author` in 95 books, `pseudonym` in 2.
- **Decision:** the matching compares only the entries with `role is null`. A book with no such entry has no author to compare: it stays without a match and is counted.
- **Alternatives considered:**
  - *The entries without a role plus a closed list of author-like roles (`Dubious author`, `pseudonym`).* It would recover at most 97 books, fewer in practice because some of them also have an entry without a role; it adds a list to keep, an arbitrary choice for the ambiguous roles (`Contributor`, `Unknown role`) and a case more to test.
  - *Every contributor.* Illustrators, translators and editors would multiply the pairs of the blocking and the false matches, for example a prolific translator compared with the works of the authors they translated.
- **Consequences:**
  - The 2,869 books without an author (anthologies and collections with editors or compilers only, and 131 books with no author entry at all) cannot be linked through the author: they enter the estimate of the recall in step 6.7.
  - The rule can be widened later without reading bronze again, because silver keeps every role (D26).

## D51. Accents removed with native Spark functions, with a count of the non-ASCII characters left

- **Status:** accepted (phase 6, before step 6.1, 2026-12-17)
- **Context:** step 6.1 normalises titles and author names of both sources before they are compared. Lower case, punctuation, spaces and the "Surname, Name" order are handled with native functions (`lower`, `regexp_replace`, `split`, `trim`) in any case. Accents are the open point: "Émile Zola" and "Emile Zola" must become equal, and Spark has no built-in function that removes them (the Spark version of the workspace runtime is to be checked when the code is written).
- **Decision:** accents are removed with native functions only: `translate` with a table of accented Latin characters and their base letters, and `regexp_replace` for the characters that become two letters (æ, œ, ß). After the normalisation the notebook counts the values that still hold non-ASCII characters and logs the most frequent ones, so a character missing from the table is visible.
- **Alternatives considered:**
  - *A pandas UDF with `unicodedata.normalize("NFKD")` that drops the combining marks.* It covers every accent of Unicode with a few lines and no table, but the data leave the JVM for a Python process, Catalyst cannot see inside the function, and NFKD does not decompose ø, ł, æ, đ and ß, which would need explicit replacements anyway.
- **Consequences:**
  - The whole normalisation stays in the JVM and in the optimised plan.
  - The table covers only the characters written in it; non-Latin alphabets (for example Cyrillic) stay as they are, and both cases show up in the count of non-ASCII values.
  - If the count shows many missing characters, a UDF can replace the accent step alone without changing the rest of the normalisation.

## D52. Blocking on the Soundex code of the author surname

- **Status:** accepted (phase 6, before step 6.2, 2026-12-17)
- **Context:** comparing every Gutenberg book with an author (75,649, D50) with every work of the subset is a cartesian product: about 8.4 million pairs with the 111 works of the 1% sample, but hundreds of millions with the full subset of phase 11 (an estimate from the sample, not a measure). Blocking compares only the pairs that share a key. A pair in two different blocks is never compared and no threshold can recover it, so a too narrow key lowers the recall without any error, while a too wide key only costs more comparisons, which the score then filters. In both sources the key starts from the normalised surname (D51), taken as the last word of the surname part, so that "Doyle, Arthur Conan" and "Arthur Conan Doyle" both give "doyle"; the exact extraction rules are written in step 6.2.
- **Decision:** a (book, work) pair is a candidate when at least one author of the book and one author of the work have the same Soundex code of the surname, computed with the native Spark function `soundex`. The notebook logs the number of candidate pairs and the size of the largest block.
- **Alternatives considered:**
  - *The normalised surname, equal in both sources.* The simplest rule to explain and verify, with the smallest blocks, but every spelling variant of a surname is a match lost for good, and transliterations (Dostoevsky and Dostoyevsky, Tolstoy and Tolstoi) are frequent among the authors of 1800-1930.
  - *A second blocking key on the title, with the union of the pairs.* It would recover books whose surname is spelt differently, but the first words of titles are generic ("adventures", "history", "life"), the blocks would be very large, and it would mostly serve the books without an author, which D50 already leaves without a match.
- **Consequences:**
  - Transliterations that keep the first letter and the consonant sounds fall in the same block; the score of step 6.3 must tell them from different surnames with the same code (Smith, Smyth, Schmidt).
  - Soundex is designed for English and keeps the first letter: variants with a different first letter (Tchaikovsky and Chaikovsky) are still lost, and show up in the recall check of step 6.7.
  - Larger blocks than the exact surname: the number of pairs and the largest block go to `docs/metrics.md`; skew is a topic of phase 11.

## D53. Normalised Levenshtein similarity for titles and author names

- **Status:** accepted (phase 6, before step 6.3, 2026-12-17)
- **Context:** every candidate pair of the blocking (D52) gets two similarities between 0 and 1: the normalised titles (D51) and the normalised full author names, taking the most similar pair of authors when a book or a work has several. The final score combines them; weights, use of the years and threshold are decided later on the real distribution of the scores. Both metrics considered are native Spark functions, as D51 requires.
- **Decision:** both similarities are `1 - levenshtein(a, b) / greatest(length(a), length(b))`, with the native `levenshtein` function.
- **Alternatives considered:**
  - *Jaccard similarity on words* (`array_intersect` and `array_union` of the `split` words). Word order does not matter and it is cheap, but one different letter makes a whole word different. On hand-computed examples it scores lower on the cases typical of these sources: one letter more ("twenty thousand leagues under the sea" and "…seas": 0.71 against 0.97 for Levenshtein), initials ("j sheridan le fanu" and "joseph sheridan le fanu": 0.60 against 0.78) and a subtitle ("pride and prejudice" and "… a novel": 0.60 against 0.70). It wins only when the same words are in a different order, which the normalisation of names already removes and which is rare in titles.
  - *Jaro-Winkler*, the usual metric for names. Spark has no native function for it, so it would need the UDF that D51 avoids.
- **Consequences:**
  - Small spelling differences, the ones that the Soundex blocking lets through, lower the score only a little.
  - Extra words lower the score a lot: step 6.1 removes the subtitle of titles (the text after a colon or a semicolon), which helps any metric.
  - The cost of Levenshtein grows with the product of the two lengths: negligible on short titles and the current number of pairs, to be measured in phase 11.

## D54. Score as a weighted mean of the two similarities, with the title weighing more

- **Status:** accepted (phase 6, step 6.3, 2026-12-17)
- **Context:** D53 gives every candidate pair two similarities, title and author. They must become one decision: link or not. The blocking (D52) groups the pairs by author surname, so inside a block most pairs have a high author similarity, also when the book is a different work of the same author (two novels by Dickens: author 1.0, title about 0.4). The title is what tells the works of one author apart.
- **Decision:** `score = w * title_similarity + (1 - w) * author_similarity`, with `w` greater than 0.5, and one threshold on the score. The use of the years is a separate choice (D55).
- **Value of `w` (2026-12-17):** `w = 0.7`, chosen on the similarities of the 1% sample (`docs/metrics.md`, step 6.3). The weakest true match has title 1.0 and author 0.53 ("The Scarlet Pimpernel", `emma orczy` and `emmuska orczy orczy`), the strongest false pair title 0.71 and author 1.0 (two "Dotty Dimple" books by the same author): any `w` above 0.62 separates them. With 0.7 they score 0.86 and 0.80. The author keeps 30% of the score, the only defence against an equal generic title by a different author when the years are missing (D55).
- **Revision (2026-12-17, 5% sample, D57):** a pair is a match only when its score reaches the threshold and its title similarity reaches a minimum of its own. With 514 works the band between the scores of true and false pairs disappeared (`docs/metrics.md`, linking with the 5% sample): true matches with a weak author similarity (title 1.0, author 0.43 to 0.65) score 0.830 to 0.894, and other books of the same author or series (title 0.81 to 0.86, author 1.0: "The boys of Columbia High on the ice" and "… on the diamond", "Children of the Ghetto" and "The Grandchildren of the Ghetto") score 0.807 to 0.903. That is the compensation named in the consequences below: no threshold on the score alone separates the two groups. With the minimum, the title decides whether the two records are the same work and the score, with the author, confirms that they are by the same person. The values of the two thresholds are chosen on the same run.
- **Thresholds (2026-12-17):** a pair is a match when it is not vetoed (D55), its title similarity is at least 0.90 and its score at least 0.80. On the 5% sample the minimum excludes every other work of the same author read by hand (the highest has title 0.86, "Le roman d'un jeune homme pauvre" and "… (Play)") and keeps the 189 pairs with title >= 0.9. With an equal title, a score of 0.80 asks for an author similarity of at least 0.33; the weakest true match read by hand has 0.43 ("Darkness and dawn", score 0.830). The score threshold is not tied closely by the data, since no pair with title >= 0.9 has a different author, and is checked again in step 6.6.
- **Alternatives considered:**
  - *A title minimum of 0.85.* It would let through the stage version of "Le roman d'un jeune homme pauvre" (title 0.86), another work, and leave more room to sequels with very similar titles, while "… (Novel)" (0.84) and "Mansfield Park [1/3]" (0.78), two true matches, stay out anyway: their loss comes from text in brackets, a matter of the normalisation.
  - *A threshold on the score alone, after the 5% sample.* At 0.85 it lets through 5 other works of the same author among the pairs read by hand and loses 2 true matches; at 0.90 it loses about ten true matches with a weak author.
  - *`w = 0.8`.* The margin between the two pairs above grows from 0.06 to 0.14 (0.91 against 0.77), but an equal title would pass with an author similarity of about 0.25, where most pairs of different authors fall (0.1 to 0.5).
  - *One threshold per similarity* (`title >= x` and `author >= y`), rejected at first and partly adopted by the revision above, which keeps the weighted score instead of a minimum on the author. No compensation, so a wrong title never passes thanks to the author, and the rule is easy to state. But there are two thresholds to tune, the boundary is a step, a true match with a lower author similarity (initials: "j sheridan le fanu" and "joseph sheridan le fanu", 0.78) is cut when `y` is high, and the value to store and to rank the multiple matches of step 6.4 would need a definition of its own.
- **Consequences:**
  - One number per pair: it is stored in `work_book_links.score` and ranks the matches of step 6.4.
  - A high author similarity can still lift a mediocre title above the threshold. The weight of the title limits this; the precision check of step 6.6 measures what is left.
  - One threshold to move to trade precision against recall.
  - The score is a sum of doubles, so it is rounded to 9 decimals before the comparison: without it, title 1 and author 1/3 give 0.7999999999999999 and miss "at least 0.80" (review of phase 6, 2026-12-18). The stored score is not rounded.
  - The margin of 0.06 is measured on 111 works: the subset of phase 11 can bring pairs into it, so `w` and the threshold are checked again by the precision and recall checks of steps 6.6 and 6.7.

## D55. The years of the authors are a veto, not a part of the score

- **Status:** accepted (phase 6, step 6.3, 2026-12-17)
- **Context:** the most similar pair of authors of a candidate pair (D53) can have a birth and a death year in both sources. On the 1% sample (`docs/metrics.md`, step 6.3) the birth years agree within one year in 39 of the 40 pairs with title similarity >= 0.9, and in 2,532 of the 9,384 candidate pairs with both years; the death years in 39 of 39 and 2,590 of 8,397. The years tell apart different people with a similar name, which the Soundex blocking lets through (D52).
- **Decision:** a pair is discarded, whatever its score, when a year of its most similar authors (birth or death) is known in both sources and differs by more than one year, and no year is known in both and agrees within one year. A missing year never discards a pair, and one agreeing year is enough to keep it. The tolerance of one year covers the uncertain years that both sources keep (D27, D34) and dates given in different calendars or by different references.
- **Revision (2026-12-17):** the first version discarded a pair when any one year differed. Its first run discarded one of the 40 pairs with an equal title, a true match: "Treasure Valley", by an author with the same full name in both sources, born 1872 in Open Library and 1876 in Gutenberg, died 1961 in both (`docs/metrics.md`, step 6.3). The rule now needs no agreeing year as well.
- **Alternatives considered:**
  - *The first version, a veto on any year that differs.* The strictest rule against people with a similar name, but it lost a true match on the sample, and no threshold brings such a pair back.
  - *A third component of the weighted score* (1 when the years agree, 0 when they do not, a neutral value when one is missing). No hard cut, so a wrong year only lowers the score, but it adds a second weight to tune on few true matches, needs an arbitrary value for a missing year, and an agreeing year lifts the pairs of the same author with another title, the case that D54 wants to keep below the threshold.
- **Consequences:**
  - The weighted score of D54 stays with two components and one weight.
  - Two different people with the same year of death (or birth) by chance are no longer vetoed: the title and the name must still be similar for the pair to pass, and step 6.6 measures what is left.
  - A wrong year in one source loses a true match for good when it is the only year known in both: the run logs every pair with title similarity >= 0.9 that the veto discards, and the precision and recall checks of steps 6.6 and 6.7 count them.
  - The years compared are those of the most similar pair of authors, not of every author of the book and of the work.

## D56. Known title tails after a comma are removed, not everything after a comma

- **Status:** accepted (phase 6, step 6.3, 2026-12-17)
- **Context:** the subtitle rule of step 6.1 cuts a title at the first colon, semicolon or line break. On the 1% sample two true matches scored about 0.67, below every reasonable threshold, because the text after a comma was kept: "Prince Otto" and "Prince Otto, a Romance", "No defence" and "No Defense, Complete" (`docs/metrics.md`, step 6.3). Nineteenth-century titles often give the genre or an alternative title after a comma, and Gutenberg adds ", Complete" to texts gathered in one volume. A lower threshold cannot recover these pairs without taking the other works of the same author, which score up to 0.80.
- **Decision:** after the subtitle rule, a title loses the text from a comma followed by one of a list of known tails, up to the end: `complete`, `or` (an alternative title) and `a` or `an` followed by `novel`, `romance`, `tale` or `story`, as whole words and in any case. When nothing is left, the title is kept as it was. The run logs, for each source, how many titles each tail changes, with examples.
- **Alternatives considered:**
  - *The comma as a subtitle separator, like the colon.* One rule with no list, covering every tail, but it also cuts titles where the comma is part of the name, leaving generic words: "Poems, Chiefly Lyrical" becomes "poems", and two collections of poems by different authors in one Soundex block would have an equal title and pass with an author similarity of about 0.43 (D54).
- **Consequences:**
  - Only the tails in the list are removed: a new one ("a Chronicle", "and Other Stories") stays, and shows up in the recall check of step 6.7, after which it can be added.
  - Spelling differences that remain after the cut ("defence" and "defense") lower the title similarity only a little (D53).
  - The rule applies to both sources, so a title with the same tail on both sides stays equal.

## D57. Open Library sample raised from 1% to 5% for the evaluation of the matching

- **Status:** accepted (phase 6, step 6.3, 2026-12-17)
- **Context:** with `openlibrary_sample_percent` = 1 the subset holds 111 works, and 42 candidate pairs have a title similarity of at least 0.9 (`docs/metrics.md`, step 6.3). Step 6.6 checks at least 50 matches by hand, so the 1% sample cannot even feed it, and the threshold would be chosen on an empty band between 0.800 and 0.858 seen on 108 works. D31 foresaw it: the fraction must leave enough linked books to evaluate the entity resolution.
- **Decision:** the default value of `openlibrary_sample_percent` in `vl_literary` becomes 5, for both workspaces. The staging tables do not change (D29): `nb_silver_openlibrary` and then `nb_silver_linking` are run again.
- **Alternatives considered:**
  - *10%.* About twice the matches and more pairs near the threshold, but every run of phase 6 is longer, it uses more of the trial capacity, and it moves towards the volume that the roadmap keeps for phase 11.
  - *Keep 1% and evaluate in phase 11.* No rerun now, but step 6.6 would have fewer than 50 matches and the threshold would rest on a handful of pairs.
- **Consequences:**
  - The sample is nested: a work is in it when `xxhash64` of its key modulo 100 is below the percentage (D31), so the 5% sample holds every work of the 1% sample, and the pairs already read by hand stay.
  - The silver MERGE inserts the new works, authors and bridge pairs and updates nothing else (D38 to D42); ratings and reading log are rewritten. The expected numbers (about 550 works, about 200 matches) are a proportion of the 1% run, not a measure.
  - The counts of phase 5 in `docs/metrics.md` stay those of the 1% sample; the 5% runs are recorded as new rows.
  - The main workspace gets 5% at its next deployment and run, after the merge of phase 6.

## D58. Several matches: only the best title of each work and of each book is kept

- **Status:** accepted (phase 6, step 6.4, 2026-12-17)
- **Context:** the thresholds of D54 give, on the 5% sample, 10 works matched by several books and no book matched by several works (`docs/metrics.md`, step 6.3). Nine are right: volumes of one work ("The missionary" I to III), duplicate Gutenberg books ("The Return of the Native", ebooks 122 and 17500) and a translation ("Jess"); after the normalisation their titles are all equal to the work's. One is wrong: "The boys of Columbia High on the ice" matches the right book (title 1.0) and another book of the series, "… on the river" (title 0.91, three edits in 34 characters). Titles of a series share a long beginning and differ by a short word, which a similarity normalised by the length hardly sees.
- **Decision:** among the matches of D54, a pair is kept only when its title similarity is the highest among the matches of its work and also the highest among the matches of its book. Ties are kept, so a work keeps every book with the same best title. Both maxima are computed with window functions over the matches, partitioned by `work_key` and by `ebook_id`.
- **Alternatives considered:**
  - *Keep every match above the thresholds* (many-to-many, with the rule in `match_rule`). No true match is lost and the two-column key of `work_book_links` already allows it, but the other book of the series stays linked to the work in the report, and series are more frequent in the full subset.
- **Consequences:**
  - A work keeps several books only when their titles are equally similar: volumes, duplicates and editions with the same title.
  - A true match is lost when a better title of the same work belongs to another book, for example a duplicate with a slightly different spelling: rare on the sample, counted by the precision and recall checks of steps 6.6 and 6.7.
  - The rule is applied in both directions at the same time, on the matches only: a pair below the thresholds never removes a match.

## D59. `work_book_links` is fully overwritten at every run

- **Status:** accepted (phase 6, step 6.5, 2026-12-17)
- **Context:** `work_book_links` does not mirror a source record: `nb_silver_linking` computes it again in full at every run from the silver tables and the rules D50 to D58. The rules may still change in steps 6.6 and 6.7 (thresholds, text in brackets, translations). The table is small: 188 rows on the 5% sample.
- **Decision:** the table is written with a Delta overwrite of all its rows, with the columns of `docs/data-model.md`: it is created empty when missing (`DeltaTable.createIfNotExists`), then its rows are replaced with `writeTo(table).overwrite(lit(True))`, which keeps the table and enforces its schema. `saveAsTable` with `mode("overwrite")` was the first version: on the first run Delta recorded it as `CREATE OR REPLACE TABLE AS SELECT`, which replaces the schema too, so it would not stop a wrong schema. Before the write, the run stops when the result is empty, has a null key or a repeated (`work_key`, `ebook_id`) pair. After the write, the run compares the new version with the previous one through Delta time travel and logs the pairs added, removed and with a changed score. `match_rule` holds the rule that produced the pair, built from the constants of the notebook (title minimum, score threshold, title weight, year veto, best title), so a row says under which thresholds it was matched.
- **Alternatives considered:**
  - *MERGE on (`work_key`, `ebook_id`), deleting the pairs no longer produced* (as the bridges, D39). Consistent with the other keyed silver tables, and a rerun on the same data writes no new version; but the source is already the complete new state, so the MERGE only compares the table with its own recomputation, and every change of a rule updates or deletes many rows through a longer code path.
- **Consequences:**
  - Rerunning gives the same rows (idempotent), but writes a new Delta version every time, even when nothing changed; at a few thousand rows the cost is negligible.
  - Readers see the old or the new version, never a half-written table: the overwrite is one Delta commit.
  - A change of the rules never leaves an old pair behind.
  - Manual verdicts of the checks of steps 6.6 and 6.7 must not be stored in this table, because the next run would remove them: they go in `docs/metrics.md`.
  - A different schema makes the write fail instead of changing the table silently.
  - Rule: MERGE for tables that mirror a keyed source, overwrite for tables without a key (D3) or derived in full at every run.
- **Correction in the review of phase 8 (2026-12-21):** the reason given for leaving `saveAsTable` was wrong. On an existing table, `saveAsTable` with `mode("overwrite")` and without `overwriteSchema` fails on a different schema just like `writeTo(...).overwrite`: tried in a schema `test` of the development workspace, a changed type failed with `DELTA_FAILED_TO_MERGE_FIELDS` and an extra column with `DELTA_METADATA_MISMATCH`, and no version was written (`docs/metrics.md`). The name `CREATE OR REPLACE TABLE AS SELECT` in the history is only how Delta logs the overwrite, not a replacement of the schema. `writeTo` stays: it is explicit, and the table is created with its schema before the first write. `ol_ratings` and `ol_reading_log`, written with `saveAsTable`, are right as they are (D3).

## D60. Precision measured on a stratified sample: every imperfect match and 50 of the perfect ones

- **Status:** accepted (phase 6, step 6.6, 2026-12-18)
- **Context:** step 6.6 checks at least 50 of the 188 saved matches by hand. The matches do not carry the same risk: most have the same normalised title and author (score 1), the others differ in the title or, more often, in the author name.
- **Decision:** the matches are split in two strata on the score stored in `work_book_links`. Every match with a score below 1 is read (about 22 expected from the counts of steps 6.3 and 6.4); of the matches with score 1, 50 are drawn at random. The precision is the mean of the two strata weighted by their size: `(N_imperfect * p_imperfect + N_perfect * p_perfect) / N`. The draw orders the pairs by a hash of a fixed seed and of the key (`xxhash64`), in `nb_test_linking`; the verdicts go in `docs/metrics.md` (D59).
- **Alternatives considered:**
  - *50 matches drawn at random from all of them.* The simplest to explain, with the precision as a plain share, but only about 6 of the 50 would be imperfect matches, where an error is more likely.
- **Consequences:**
  - The plain share of right pairs in the sample is not the precision: the imperfect matches are over-represented, so the weights are needed.
  - Only the stratum with score 1 has a sampling error: the other one is read in full. With no error in 50 pairs, the error rate of that stratum can still be up to about 3 / 50 = 6% (rule of three, 95% confidence).
  - The same seed and the same matches give the same sample in every session. `rand(seed)` would not guarantee it, because its values depend on how the rows are split into partitions.
  - The sample is drawn from the 5% sample of Open Library (D57): the precision on the full subset is an extrapolation.

## D61. A match is right when the ebook holds the same work, in any language or volume

- **Status:** accepted (phase 6, step 6.6, 2026-12-18)
- **Context:** the checks of steps 6.6 and 6.7 need a definition of a right match. The linking finds Gutenberg translations whose title is equal after the normalisation ("Jess" in French, "The Alhambra" in Finnish) and the single volumes of a work.
- **Decision:** a match is right when the ebook holds the text of the work, whole or one of its volumes, in the original language or in a translation. Another book of the same series, a play adapted from a novel or another work with the same title is an error.
- **Alternatives considered:**
  - *Only the original language counts.* "Available on Gutenberg" would be stricter in Q4, but the works of Open Library have no language (D2), so the rule could not be applied reliably.
- **Consequences:**
  - It follows Open Library, where a work groups all its editions, translations included.
  - Q3 and Q4 can count as available a work that Gutenberg holds only in translation. It does not happen for the two translations known on the 5% sample: both works also have an English ebook.
  - A translation with a different title ("De Roode Pimpernel") is not found by the linking. It lowers the recall only when the work has no other match, because step 6.7 counts works (D62).

## D62. Recall measured on the works without a match, with a stratified sample

- **Status:** accepted (phase 6, step 6.7, 2026-12-18)
- **Context:** the recall needs the number of matches that were missed, which can only be estimated by reading records without a match. On the 5% sample, 176 of 514 works are linked and 338 are not. The best title among the candidates of each one says where a miss is more likely: from the counts of step 6.3, 46 works have a title similarity between 0.5 and 0.9, 7 have no candidate and 285 only have lower titles.
- **Decision:** the recall is counted on works: `linked works / (linked works + missed works)`, where a missed work has no match but is on Gutenberg by the definition of D61. The works with a similar title (0.5 or more) and those without a candidate are all read, and 50 of the others are drawn with the hash of D60. Missed works = those found in the first two groups + (size of the third group / 50) * those found in the 50. `nb_test_linking` shows, next to each work, the most similar titles of the whole catalogue and the closest books by a contributor with the same surname, so an error of the blocking or of the roles (D50) can be seen too. To use the same normalisation, its functions move from `nb_silver_linking` to `nb_silver_common`.
- **Alternatives considered:**
  - *50 works drawn at random from the 338.* A plain share, but only about 8 of the 50 would come from the two groups where a miss is more likely.
  - *A sample of the unmatched books*, as the roadmap says. Gutenberg has about 75,000 books and the sample of Open Library is 5%: almost no unmatched book has its work in the sample, so reading them would say nothing about the linking.
- **Consequences:**
  - The measure is the one Q3 and Q4 need: whether a work is available, not how many of its ebooks are linked. A missed second ebook of a linked work does not count.
  - Each miss found among the 50 weighs about 6 works (285 / 50), so the estimate has a wide margin.
  - A book published under a completely different title, or under another author name, can be missed by the reader too: the true recall can be lower than the estimate.

## D63. Volumes, "(Novel)" and "and other stories" are removed from the end of titles

- **Status:** accepted (phase 6, after step 6.7, 2026-12-18). Confirmed on the 5% sample: 18 pairs added, all right, none removed; works linked from 176 to 186, recall from 78.5% to 83.0% on the same evidence (`docs/metrics.md`).
- **Context:** the recall of step 6.7 is about 78%. Among the causes of the missed matches, a volume or a text in brackets at the end of the title and a longer title on one side are the ones a title rule can reach. One round of changes is made, then the phase closes with the result it gives.
- **Decision:** after the tails of D56, `normalize_title` cuts three more tails, with what follows them: a volume with its number (`, vol. 1 of 2`, `(Vol. 2 of 2)`, `, Tome 1`, `[1/3]`), `(Novel)`, and `and other stories` or `& other tales`. A tail is cut only after some text of the title, so `Volume 1` alone is kept. Every pair that the change adds or removes is read by hand from the log of `nb_silver_linking`; the recall is measured again with another seed (`RECALL_SEED`).
- **Alternatives considered:**
  - *Accept the recall of 78%.* Nothing more to check, and the limits are already measured, but simple cases such as "Mansfield Park [1/3]" stay out.
  - *Remove every text in brackets.* One rule instead of two, but "Le roman d'un jeune homme pauvre (Play)" would match the novel, an error by D61.
  - *Include the authors with a role, or other names of an author.* They weigh as much as the titles among the misses, but the first one brings in editors and contributors, with more wrong matches, and the second one needs a source of pseudonyms.
- **Consequences:**
  - "Part" and "Book" with a number are not cut: "Henry IV, Part 1" and "Part 2" are two works.
  - A collection and its title story get the same title ("X" and "X and Other Stories"). When the ebook holds only the story, the match with the collection is wrong: a risk for the precision, checked on the added pairs.
  - When the three cuts leave only punctuation (the title `"Volume 1"`, in quotes), they are not applied, so the title does not become null (review of phase 6, 2026-12-18).
  - An alternative title after `or` without a comma ("Tom Swift and His Photo Telephone or the Picture That Saved a Fortune") is still missed: cutting at every `or` would break titles where it is a normal word.
  - `match_rule` holds the thresholds, not the version of the normalisation: the pairs of two versions are compared through the Delta history (D59).

## D64. Gold is loaded by stored procedures in the SQL database project

- **Status:** accepted (phase 7, before step 7.1, 2026-12-18). Confirmed on the same day in the development workspace: a trial procedure, published by `fab deploy`, read `lh_silver` and returned 514 rows for `ol_works` and 206 for `work_book_links`, as in silver. The trial procedure was then removed from the repository.
- **Context:** gold is loaded with T-SQL from `lh_silver` (D6), and the tables of `wh_gold` are in a SQL database project (D14). The load code needs a place in the repository and a way to be run by the pipeline.
- **Decision:** the load is written as stored procedures of `wh_gold`, one `.sql` file each in `fabric/gold/wh_gold.Warehouse/dbo/StoredProcedures`, published by `fab deploy` with the tables.
- **Alternatives considered:**
  - *T-SQL notebook.* Code and explanations in one place, easy to run in pieces, but it does not support parameter cells, so the pipeline cannot pass values to it, and every cell runs in its own session, so variables do not carry over.
- **Consequences:**
  - Tables and load logic are in one project, reviewed and deployed together.
  - The procedures accept parameters, so the pipeline can pass them the values that T-SQL cannot read from the variable library (D8).
  - The procedures read another database with a three-part name (`lh_silver.dbo.<table>`). The documentation read does not say whether the project accepts it at deployment; the trial shows that it does.
  - The Warehouse is published before the lakehouses, so in an empty workspace `lh_silver` does not exist yet when the procedures are created. This case is not covered by the trial in the development workspace.

## D65. Gold dimensions are updated with MERGE

- **Status:** accepted (phase 7, before step 7.1, 2026-12-18). Tried on the same day in the development Warehouse, on a test table with an `IDENTITY` key.
- **Context:** the surrogate keys are `IDENTITY` values (D6) and must stay the same between runs, so a dimension cannot be emptied and reloaded. The documentation of `MERGE` says that Azure Synapse does not support its `INSERT` on tables with an `IDENTITY` column, and does not say whether this applies to Fabric.
- **Decision:** the dimensions with an `IDENTITY` key are updated with one T-SQL `MERGE` on the source key. In the trial, a second `MERGE` changed the title of a row and added a new one: the existing rows kept their keys, and the row with key -1, inserted with `IDENTITY_INSERT`, was not touched.
- **Alternatives considered:**
  - *`UPDATE` of the changed rows, then `INSERT` of the new ones.* Each step is easy to read and gives its own row count, but the two statements need a transaction to be atomic, and the rule is split in two places.
- **Consequences:**
  - The logic is the one of silver (D38), in another language.
  - `MERGE` has no `OUTPUT` clause in Fabric: the rows inserted and updated are not counted separately by the statement.
  - The comparison of the columns must handle nulls: `<>` with a null is never true, so a year that becomes known would not be updated.
  - The values of the keys are large and not in order of arrival (in the trial the row added last had a smaller key than the first ones): they are never used to sort or to find the newest row.
  - A `WHEN NOT MATCHED BY SOURCE` clause must leave out the row with key -1, which is not in the source.

## D66. Gold dimensions keep no history (SCD type 1)

- **Status:** accepted (step 7.3, 2026-12-18).
- **Context:** works and authors change between two dumps of Open Library. A dimension can overwrite the old values (type 1) or close the old row and add a new version with its validity dates (type 2).
- **Decision:** `dim_work` and `dim_author` are type 1: one row per work and per author, with the values of the last snapshot.
- **Alternatives considered:**
  - *SCD type 2.* It shows the data as it was on a given date, but here a change is mostly a correction of the record, not a change in the real world: a book was not first published in 1899 and later in 1901. The old ratings would stay linked to the wrong version, so in Q2 one work would fall in two decades. Every count of works and the bridge would also have to filter the current version.
- **Consequences:**
  - No validity columns, and the source key is unique in each dimension.
  - Gold cannot show an earlier value: no question of `docs/requirements.md` needs it.
  - After a correction, the numbers of past periods change too, because all the facts use the corrected value.

## D67. Gold deletes the dimension rows that are no longer in silver

- **Status:** accepted (phase 7, before step 7.1, 2026-12-18).
- **Context:** silver deletes the works and authors that disappear from the source (D42), and left open what gold does with their rows.
- **Decision:** the `MERGE` of the dimensions deletes the rows that are not in silver (`WHEN NOT MATCHED BY SOURCE ... THEN DELETE`), except the "Unknown" row. The facts and the bridge are reloaded from silver in the same transaction as the dimensions, so none of them points to a deleted key.
- **Alternatives considered:**
  - *Keep the row with an `is_deleted` flag.* A work that comes back finds its old key, and what disappeared stays visible, but every query and measure must filter the flag: in Q3 and Q4, which count works from `dim_work`, a forgotten filter counts a deleted work as never read.
- **Consequences:**
  - Each dimension has the rows of its silver table plus the "Unknown" row: a simple check for phase 8.
  - A work that comes back gets a new key, which is harmless because the facts and the bridge are reloaded with it.
  - An empty silver table would delete the whole dimension: the procedure must stop before writing when its source is empty, as the MERGE of silver does.

## D68. `dim_date` covers the whole years of the events

- **Status:** accepted (step 7.2, 2026-12-18).
- **Context:** `dim_date` needs a row for every day with an event, with no missing day inside a year, so that the time functions of Power BI work.
- **Decision:** the load computes the range from silver, from 1 January of the year of the first event to 31 December of the year of the last one, and adds only the missing days. The key is the date as a number (`20261130`), computed and not an `IDENTITY`: a date never changes, so a key with a meaning is safe here.
- **Alternatives considered:**
  - *A fixed range, for example from 2015 to 2035.* Loaded once and predictable, but the limits are written by hand, an event outside them would have no date, and the report would show empty years.
- **Consequences:**
  - A dump with events of a new year extends the table without a change to the code.
  - Days are never deleted: if the first event of a later dump falls in a later year, the older years stay.

## D69. The answers to Q1-Q4 are views of the Warehouse

- **Status:** accepted (step 7.7, 2026-12-18). Confirmed on the same day in the development workspace: the six views are published by `fab deploy`, and their totals match the fact tables (`docs/metrics.md`).
- **Context:** the questions of `docs/requirements.md` are answered in SQL on gold, and phase 10 must check that the report gives the same numbers.
- **Decision:** one view per question and grouping in the SQL database project of `wh_gold` (`vw_q1_...` to `vw_q4_...`), published with the tables.
- **Alternatives considered:**
  - *SQL scripts in the repository, run by hand.* They can hold the sort order and several steps, but nobody notices when a change to the tables breaks them.
- **Consequences:**
  - The counting rules (`docs/data-model.md`) are written once, and anyone can query the answers.
  - A view has no sort order: the query that reads it adds the `ORDER BY`.
  - The report does not read the views: it has its own measures on the tables, so the comparison is between two independent calculations.

## D70. Works published before the birth of their authors are left out of the subset

- **Status:** accepted (phase 7, after step 7.7, 2026-12-18). Confirmed on the same day in the development workspace: the 8 works, their authors, events and links left silver and gold, and nothing else changed (`docs/metrics.md`).
- **Context:** the answers to Q1 showed The Last Unicorn, with 1900 as its year and an author born in 1939, as the most read work. In the 5% sample 8 works of 514 have a year not after the birth of their oldest known author; all the years are round (1800, 1900, 1920), probably placeholders for an uncertain date. They are 64 of the 308 "Already Read" entries (20.8%, `docs/metrics.md`).
- **Decision:** `nb_silver_openlibrary` leaves these works out of the subset, with the reason `before_author_birth`, counted and listed in the log. The rule applies only when the birth year of every author of the work is known: with one unknown, the year could be right. An author entry without a key (D35) counts as an unknown author (review of phase 7, 2026-12-18).
- **Alternatives considered:**
  - *Keep the works without a year.* No work and no event is lost, but works of the late 20th century would stay in the rankings of a subset defined by the year, with an exception to the rule that a work without a year is left out (D37).
- **Consequences:**
  - The rule is in silver, so the linking and gold work on the same works; the MERGE of the dimensions deletes the works already loaded (D67).
  - Some works of the right period are lost too (Jess, Saved at sea): their true year is not in the source.
  - Only the impossible years are found. A wrong year after the birth of the author stays (The Return of the Native has 1922, but is from 1878), and so do the works whose authors have no birth year.

## D71. Quality checks in PySpark, with a Delta log table

- **Status:** accepted (step 8.1, 2026-12-18)
- **Context:** Delta tables do not enforce primary keys, and the Warehouse declares them only as `NOT ENFORCED`: a repeated key would multiply the rows of a join without an error. The data must be checked after silver and before gold is written.
- **Decision:** the checks are written in PySpark, in a notebook of this repository, and every result is saved in a Delta log table. No external library is used.
- **Alternatives considered:**
  - *Great Expectations.* A known name, with many checks ready and its own reports, but it is a library to install and configure, the Microsoft Learn tutorial pins a version before 1.0, and a log table that can be queried would still need code of ours.
  - *Constraints of materialized lake views.* Native in Fabric (`ON MISMATCH DROP` or `FAIL`), but they only apply to the views themselves: the silver tables, loaded with MERGE (D38), would have to be rewritten.
- **Consequences:**
  - The code that runs the checks, gives them a severity and writes the log is ours, to be written and tested.
  - The log keeps the history of the runs, which the comparison with the previous load needs (step 8.4).
  - The log must be written before the notebook stops on a blocking error, or the result that explains the stop is lost.

## D72. Quality checks as a declarative list, run by one loop

- **Status:** accepted (step 8.2, 2026-12-18)
- **Context:** most checks have the same form: count the wrong rows and compare the count with a limit. Each one needs a severity and a row in the log (D71).
- **Decision:** every check is an entry of one list, with its name, table, severity and a query that returns the count of wrong rows. A single loop runs the list and writes the log. Repeated queries, such as those on the keys, are generated by a small function.
- **Alternatives considered:**
  - *One PySpark function per check.* More freedom, and each function can be tested on its own, but the code for the log and the severity is repeated and can be forgotten, and the whole notebook must be read to know what is checked.
- **Consequences:**
  - A new check costs one entry, and the list is the base of the documentation of step 8.7.
  - A check that does not fit in one query, such as the comparison with the previous load (step 8.4), may need an extension of the entry.

## D73. Severity of the checks on keys and on rows without a dimension

- **Status:** accepted (step 8.2, 2026-12-18)
- **Context:** gold links an event without a work and a pair without an author to the "Unknown" rows, so neither breaks the load. Their causes differ. The source names authors that are not in its dump (D35). An event without a work cannot come from the source: since D37 silver keeps only the events of the works of the subset.
- **Decision:** the severity follows the cause. What the source can legitimately do is a warning; what only an error of ours can produce is blocking. Null or repeated keys and events whose work is not in `ol_works` are blocking; pairs of `ol_work_authors` whose author is not in `ol_authors` are a warning.
- **Alternatives considered:**
  - *Both kinds of rows without a dimension as warnings.* The load never stops for them and the totals stay complete, but a silver loaded only in part would reach the report, and nobody notices if the log is not read.
- **Consequences:**
  - A run of `nb_silver_openlibrary` that stops between the MERGE of the works and the overwrite of the events can leave events of deleted works, because a Delta write is atomic on one table only: the check finds it, and running the notebook again repairs it.
  - One event without a work is enough to stop the load of gold.
  - The "Unknown" work of gold stays as a second guard.
  - The same rule makes blocking the rows that point to a record no longer in silver: pairs of `ol_work_authors` without their work, entries of `pg_book_authors` without their book, and links of `work_book_links` without their work or book (added by the review of phase 8). Our code writes them from the tables they point to.

## D74. The log of the quality checks is in the schema `quality` of `lh_silver`

- **Status:** accepted (step 8.2, 2026-12-18)
- **Context:** the results of the checks are saved in a Delta table (D71), which can live next to the tables it describes or in an item of its own.
- **Decision:** the table is `quality.check_results` of `lh_silver`, one row per check and run. It is only appended to, also by a rerun on the same data: every run is an event of its own, with its `run_id`.
- **Alternatives considered:**
  - *A dedicated lakehouse, for example `lh_monitoring`.* Separate permissions, a history that survives if silver is created again, and a place for the logs of the pipeline, but one more item, with its SQL endpoint, to deploy and document in two workspaces, for a few rows per run. It would be the choice with several projects sharing the logs, or with people who may read the logs but not the data.
- **Consequences:**
  - The schema keeps the log apart from the clean tables of `dbo`, as `staging` does for the raw copies.
  - Deleting `lh_silver` deletes the history of the checks too.

## D75. Plausible values: rules of the checks on years, languages and events

- **Status:** accepted (step 8.3, 2026-12-18)
- **Context:** the real values were profiled before the rules (`docs/metrics.md`). 85 entries of the Gutenberg contributors have a life of 101 to 120 years, none is longer. The language codes mix parts of ISO 639: 2 letters (`en`), 3 letters (`rmq`) and families of languages (`myn`, `nai`). Among the authors of works published by 1930 there is one born in 1960.
- **Decision:** the severity follows D73.
  - Blocking: a rating outside 1 to 5, a shelf outside the four of the source, a work outside the period of the subset. Silver already leaves them out.
  - Warning: a death before the birth or a life of more than 120 years; an author born in the year of publication of the work or later; a language that is not written as codes of 2 or 3 lower case letters separated by `; `.
- **Alternatives considered:**
  - *Languages checked against the official ISO 639 list.* It would also find a code that does not exist, such as `xx`, but the codes of the catalogue come from several parts of the standard, so the list would be one more source to download and maintain, for a column that is not in gold and that no question uses.
  - *A limit of 100 years for a life.* It would give 85 warnings, nearly all for plausible lives.
  - *A minimum length of life.* The only life under 15 years cannot be verified: it would give the same warning at every run, and a warning that is always on is no longer read.
- **Consequences:**
  - A null counts as wrong for the rating, the shelf, the year of the work and the language, and as unknown for the years of the authors.
  - A well-formed code that does not exist passes.

## D76. The row counts of every run are kept in a table, and compared with the last good run

- **Status:** accepted (step 8.4, 2026-12-18)
- **Context:** the checks on single rows all pass when a table loses most of its rows, or all of them. The number of rows must be compared with the one of the previous load.
- **Decision:** `nb_quality_silver` saves the rows of every silver table in `quality.row_counts`, with the `run_id` of D74. The comparison is with the last run without a blocking failure, not with the last run.
- **Alternatives considered:**
  - *The Delta history, with time travel (`VERSION AS OF`).* No table to add, but a version does not say whether that load had passed the checks, versions and loads do not match (a MERGE that changes nothing writes no version, D48, while the overwrite of the events always writes one), and `VACUUM` removes the files of the old versions.
- **Consequences:**
  - With the last run as reference, a blocked load would pass at the second attempt, compared with itself.
  - The first run has nothing to compare with.
  - The table also gives the history of the rows over time.

## D77. Change in the number of rows: a warning over 10%, blocking over 50%

- **Status:** accepted (step 8.4, 2026-12-18); the two limits are first values, to be reviewed with the next Open Library dump
- **Context:** the rows of every silver table are compared with the last good run (D76). No second real snapshot has been loaded yet, so the normal change from one month to the next is not known.
- **Decision:** a change over 10% of the rows of the last good run is a warning, over 50% is blocking, both up and down. An empty table is always blocking. The notebook parameter `accept_row_changes`, `False` by default, turns the blocking change into a warning for one run.
- **Alternatives considered:**
  - *Only a warning over 10%, and blocking only for an empty table.* Simpler, with no parameter, but a silver that lost 80% of its works would reach the report.
- **Consequences:**
  - An increase is checked too: the ratings and the reading log have no key (D3), so rows loaded twice are found only by their number.
  - A change made on purpose, such as a larger sample (phase 11), is blocked until the notebook runs once with `accept_row_changes = True`. That run is a good one, so its counts become the reference. The parameter is a notebook parameter and not a variable of `vl_literary`, because it is for a single run.
  - The limits are the same for every table: on the small ones (154 ratings in the 5% sample) a few rows are already a large share.

## D78. An old snapshot is a warning, never blocking

- **Status:** accepted (step 8.4, 2026-12-18)
- **Context:** when a source stops publishing, or the download keeps finding the same file, nothing fails and the report grows old in silence.
- **Decision:** `nb_quality_silver` compares the date of the snapshot of each source with a limit, 45 days for Open Library and 90 for Gutenberg, and an older one is a warning.
- **Alternatives considered:**
  - *Blocking.* Nobody could miss it, but the load would stop for a delay of the source that cannot be solved here. It would fit a report used for daily decisions.
- **Consequences:**
  - Old data that are right stay available, but somebody must read the warning.
  - The limits follow the sources: a monthly dump with two weeks of margin, and a catalogue declared weekly that has already stayed the same for more than a month (`docs/dataset.md`).
  - The age is that of the data, not of the download (D20).
  - For Gutenberg the date is that of the last folder of bronze: if bronze has a new file and `nb_silver_gutenberg` has not run yet, the check sees the new date. The same holds for Open Library, whose date is read from staging: if `nb_staging_openlibrary` loaded a new dump and `nb_silver_openlibrary` has not run yet, the check sees the date of the new dump.

## D79. The gate before gold is a dependency of the pipeline

- **Status:** accepted (step 8.6, 2026-12-21)
- **Context:** `nb_quality_silver` already stops with an error when a blocking check fails (D73), but nothing yet keeps `usp_load_gold` from running after that error.
- **Decision:** a pipeline runs `nb_quality_silver` with a Notebook activity and `usp_load_gold` with a Stored procedure activity, joined by an *on success* dependency: when the notebook fails, the procedure is not run. Phase 8 builds only these two activities; phase 9 adds bronze, silver and linking before them (step 9.1).
- **Alternatives considered:**
  - *The gate inside `usp_load_gold`.* The procedure would read the last run from `lh_silver.quality.check_results` and stop with `THROW`, so the gate would hold however the procedure is called. It ties gold to the format of the log table, the SQL analytics endpoint of `lh_silver` can return a run that is not the last one (D6), and the dependency between activities is the usual pattern of Data Factory and of the DP-700 exam.
- **Consequences:**
  - A call of `usp_load_gold` by hand, outside the pipeline, is not checked: gold is loaded only by the pipeline.
  - A warning does not make the notebook fail, so it does not stop gold; it is read in `quality.check_results`.
  - A notebook that fails for any other reason, such as a lost Spark session, also stops gold: the safe side.
  - The refresh of the SQL analytics endpoint of `lh_silver` before gold (D6) is added between the two activities in step 9.3.

## D80. A parent pipeline invokes `pl_load_gold` as a child

- **Status:** accepted (step 9.1, 2026-12-21)
- **Context:** `pl_load_gold` runs the quality checks and the gold load behind the gate of D79. Phase 9 must run the whole flow, bronze → silver → linking → checks → gold, and step 9.2 may give the two sources different schedules.
- **Decision:** a new parent pipeline runs the bronze, silver and linking notebooks, then calls `pl_load_gold` with an *Invoke pipeline* activity that waits for the child to finish. `pl_load_gold` stays as it is, with the checks and the gold load.
- **Alternatives considered:**
  - *One flat pipeline.* The bronze, silver and linking activities would be added inside `pl_load_gold`. One graph is simpler to monitor and draw, and no parameter passes between pipelines, but gold could no longer be reloaded alone, and two schedules (step 9.2) would need the activities of gold to be repeated in two pipelines.
- **Consequences:**
  - Gold can still be reloaded alone by running `pl_load_gold`, with the gate of D79 unchanged.
  - Two parent pipelines, one per source, can share the same child if step 9.2 chooses two schedules.
  - Parameters such as `accept_row_changes` (step 9.3) pass from the parent to the child as pipeline parameters.
  - A run is monitored on two levels: the parent and, inside it, the run of the child.
  - The Invoke pipeline activity refers to the child by its ID, which may need a new rule in `deploy/parameter.yml`; checked at the first deployment.

## D81. One Notebook activity per notebook

- **Status:** accepted (step 9.1, 2026-12-21)
- **Context:** the parent pipeline of D80 must run two Python notebooks for bronze (`nb_bronze_openlibrary`, `nb_bronze_gutenberg`) and four PySpark notebooks for silver and linking (`nb_staging_openlibrary`, `nb_silver_openlibrary`, `nb_silver_gutenberg`, `nb_silver_linking`), in the order of their inputs.
- **Decision:** every notebook is a Notebook activity of the parent pipeline, and the order is given by the dependencies between the activities. Each activity has its own retry and timeout (step 9.3).
- **Alternatives considered:**
  - *An orchestrator notebook with `notebookutils.notebook.runMultiple`.* The pipeline would run one notebook, which runs the others as a DAG written as a Python dictionary, in one Spark session: faster to start and cheaper in capacity, and close to an Airflow DAG. The pipeline would show a single activity, so the state and duration of each step would be read only in the log of the orchestrator, retries and timeouts would be written in the dictionary, and it is not known whether it can run the Python notebooks of bronze together with the PySpark ones.
- **Consequences:**
  - The Monitoring hub shows the state and the duration of every notebook, and a failure names the notebook that failed.
  - Each PySpark activity may start its own Spark session: the start-up time is measured in `docs/metrics.md`.
  - The notebooks are referred to by their IDs in the pipeline, which may need new rules in `deploy/parameter.yml`, as for `pl_load_gold` (step 8.6).

## D82. Each PySpark activity starts its own Spark session

- **Status:** accepted (step 9.1, 2026-12-21)
- **Context:** the parent pipeline of D80 runs four PySpark notebooks one after the other (D81). By default every Notebook activity starts its own Spark session; a pipeline can also let activities with the same session tag share one session, with high concurrency.
- **Decision:** the activities keep the default: one Spark session each. No Spark setting of the workspace changes.
- **Alternatives considered:**
  - *One shared session (high concurrency for pipelines).* Only one start-up for the whole chain, so faster and cheaper, and a topic of the DP-700 exam. It probably needs a Spark setting of the workspace turned on, to be documented in `docs/setup.md`, and the notebooks share the memory of the session, so the DataFrames that `nb_silver_openlibrary` keeps cached would stay there for the next notebook.
- **Consequences:**
  - Each notebook runs in a clean session, as it does when run by hand.
  - The start-up time of each session is measured in `docs/metrics.md`; the shared session can be measured against it in phase 11, with the full subset.

## D83. The child pipeline is called with the legacy Invoke pipeline activity

- **Status:** accepted (step 9.1, 2026-12-21)
- **Context:** Fabric has two activities to call a pipeline from another (D80). The page "Invoke pipeline activity" of Microsoft Learn (updated 2026-05-07) describes them: *Invoke pipeline (Legacy)* calls only Fabric pipelines of the same workspace and is monitored only in the parent; *Invoke pipeline* also calls pipelines of other workspaces, of Azure Data Factory and of Synapse, monitors the child, and needs a connection stored in the Fabric credentials store, with an organizational account, a service principal or a workspace identity.
- **Decision:** the parent pipeline calls `pl_load_gold` with *Invoke pipeline (Legacy)*, waiting for the child to finish. Parent and child are always in the same workspace.
- **Alternatives considered:**
  - *Invoke pipeline, with a connection.* The current activity, with the child monitored from the parent. The connection is not an item of the workspace, so it is not in the repository: it must be created by hand on every account and documented in `docs/setup.md`, and its ID differs between workspaces. With an organizational account the pipeline runs with the token of one user; a workspace identity needs the tenant setting "Service principals can call Fabric public APIs", which may not be allowed on a company tenant.
- **Consequences:**
  - No manual step and no credential outside the repository: the project stays reproducible on another account with `fab deploy` alone.
  - The run of the child is opened from the Monitoring hub, not from the activity of the parent.
  - The page does not say that the legacy activity is deprecated. If it is retired, or if a pipeline of another workspace must be called, the parent moves to the new activity with a connection.

## D84. The parent pipeline refers to the child by its logical ID

- **Status:** accepted (step 9.1, 2026-12-21)
- **Context:** the first deployment of `pl_load_all` from the feature branch (2026-12-21) worked, but published `pl_load_all` before `pl_load_gold`. The exported Invoke pipeline activity stores the ID of `pl_load_gold` in the development workspace (`referenceName`), and a rule of `deploy/parameter.yml` replaced it with `$items.DataPipeline.pl_load_gold.$id`. fabric-cicd 1.5.0 orders the pipelines by their references only when `referenceName` holds the logical ID of a pipeline of the repository (`find_referenced_datapipelines` in `_datapipeline.py`); with a workspace ID it finds no reference and publishes in alphabetical order. In the development workspace `pl_load_gold` already existed, so the rule found its ID; in an empty workspace the child would not exist yet when the parent is published.
- **Decision:** `referenceName` holds the logical ID of `pl_load_gold`, from its `.platform` file, and the rule for its ID is removed from `deploy/parameter.yml`. fabric-cicd publishes the child first and replaces the logical ID with the ID of the child in the target workspace, as it does for every logical ID of the repository.
- **Alternatives considered:**
  - *Keep the rule and rename the pipelines so that the child comes first in alphabetical order.* It works only by chance of the names and hides the dependency.
  - *Keep the rule and deploy twice in a new workspace.* A manual step for every new account, against the README rule of one deployment.
- **Consequences:**
  - The publish order follows the dependency, in any workspace.
  - After every `fab export` of `pl_load_all`, the workspace ID in `referenceName` must be replaced again with the logical ID (`docs/setup.md`, Rules that matter).
  - Logical IDs made only of zeros are skipped by the replacement of fabric-cicd, so the zero `logicalId` of `pl_load_all` and `nb_bronze_openlibrary` does not clash.

## D85. One weekly pipeline; Open Library staging and silver only for a new dump

- **Status:** accepted (step 9.2, 2026-12-21)
- **Context:** Open Library publishes its dumps once a month; the Gutenberg catalogue is declared weekly but was more than a month old on 2026-12-14 (`docs/dataset.md`). The first run of `pl_load_all` took about 23 minutes with no new file, about 8 of them in `nb_staging_openlibrary`, which rewrites `staging` at every run (D33). Linking and gold read both sources.
- **Decision:** `pl_load_all` is the only scheduled pipeline, once a week. `nb_bronze_openlibrary` ends with `notebookutils.notebook.exit`, `true` when it downloaded at least one new dump file and `false` otherwise. An If Condition activity after `bronze_openlibrary` runs `staging_openlibrary` and `silver_openlibrary` only when the exit value is `true` or the boolean pipeline parameter `force_openlibrary` is true (default false). Gutenberg, linking, the checks and gold run every week.
- **Alternatives considered:**
  - *Two parent pipelines, Open Library monthly and Gutenberg weekly, each followed by linking and `pl_load_gold`.* Simple graphs and no change to the notebooks, but the tail is repeated in two pipelines, two runs that overlap would run linking and gold at the same time on the same tables, and the monthly schedule must guess the day of the dump.
  - *Skip inside `nb_staging_openlibrary` when `staging` already holds the bronze snapshot.* Already rejected in D33: a hidden state in the notebook.
- **Consequences:**
  - One schedule, so no two loads overlap; a new Open Library dump is loaded at most a week after it appears in bronze.
  - The skip is visible in the graph and in the Monitoring hub.
  - If a run downloads a new dump and then fails in staging or silver, the next run finds the files in bronze and skips Open Library: that run is repeated with `force_openlibrary` set to true. The freshness check of D78 warns when the snapshot in staging gets old.
  - A run with no new dump still runs silver Gutenberg, linking, the checks and gold: its duration is measured in `docs/metrics.md`.
  - `nb_bronze_openlibrary` run by hand ends with the exit value; `exit` must stay in its last cell.

## D86. The SQL analytics endpoint of `lh_silver` is refreshed by a notebook before gold

- **Status:** accepted (step 9.3, 2026-12-21)
- **Context:** `usp_load_gold` reads `lh_silver` through its SQL analytics endpoint (D6). The endpoint syncs the metadata of the Delta tables asynchronously, so right after the silver notebooks and the checks it may still see the previous version of a table, with no error. The Fabric REST API has a call that refreshes the metadata of a SQL analytics endpoint on demand.
- **Decision:** a small Python notebook calls the refresh API for the SQL analytics endpoint of `lh_silver`, with the identity the notebook runs with, waits for the result and logs it. It runs in `pl_load_gold` before `load_gold`.
- **Alternatives considered:**
  - *A Web activity in the pipeline that calls the REST API.* The approach native to Data Factory, with no Spark session to start, but it needs a connection with credentials: the same problem as the new Invoke pipeline activity in D83 (a manual step on every account, an ID that differs between workspaces, and a tenant setting that a company tenant may not allow).
- **Consequences:**
  - No connection and no credential outside the repository: the project stays reproducible with `fab deploy` alone.
  - One more Notebook activity, with the start of its session, in every run of `pl_load_gold`.
  - The notebook can fail the run when a table does not sync, instead of letting gold load an old version.
  - An empty list of tables also fails the run: the sync cannot be confirmed (review of phase 9; it was a warning before).

## D87. Timeout and retry set per activity

- **Status:** accepted (step 9.3, 2026-12-21)
- **Context:** every activity of `pl_load_all` and `pl_load_gold` had the default policy: timeout 12 hours, no retry. A stuck notebook would use the capacity for half a day. A retry runs the whole activity again, so it is safe only for an idempotent activity, and useful only for an error that can go away (a Spark session that does not start, a network error). A timeout counts as a failure, so an activity with one retry can last up to twice its timeout. The durations measured in the development workspace on the 5% sample are in `docs/metrics.md` (step 9.1 and 9.2 runs).
- **Decision:** timeout of about three times the longest measured duration, rounded up, at least 15 minutes; one retry after 300 seconds where the error can be transient and the activity is idempotent.

  | Activity | Longest measured | Timeout | Retry |
  |---|---|---|---|
  | `bronze_openlibrary` | 1 min 15 s, no new dump | 2 h | 0 |
  | `bronze_gutenberg` | 30 s | 15 min | 1 |
  | `staging_openlibrary` | 9 min 6 s | 30 min | 1 |
  | `silver_openlibrary` | 12 min 38 s on the full subset (6 min 7 s on the sample) | 40 min (20 min until step 11.1) | 1 |
  | `silver_gutenberg` | 1 min 20 s | 15 min | 1 |
  | `silver_linking` | 9 min 5 s on the full subset (7 min 7 s on the sample) | 30 min | 1 |
  | `quality_silver` | 1 min 37 s | 15 min | 0 |
  | refresh of the SQL analytics endpoint (D86) | 31 s | 15 min | 1 |
  | `load_gold` (stored procedure) | about 2 min, the child pipeline | 15 min | 0 |
  | refresh of `sm_literary` (D97, added in step 10.2) | 29 s | 15 min | 1 |

  The legacy Invoke pipeline activity has no policy of its own: the child is bounded by the timeouts of its activities.

  The interface refuses a timeout below 10 minutes or above 7 days (format `D.HH:MM:SS`, seen on 2026-12-21): every value above is within the limits, and a revision in phase 11 cannot go below 10 minutes.
- **Reasons for the exceptions:**
  - `bronze_openlibrary`: the download of a new dump inside the pipeline has not been measured, so its timeout stays wide. No retry: if a run downloads every new file and then fails, a retry finds the files in bronze and returns `false`, so the run succeeds and skips Open Library with no error (the case of D85). Without retry the failure stays visible and the run is repeated with `force_openlibrary`. Network errors are already retried inside the notebook (`with_retries` in `nb_bronze_common`, 3 attempts).
  - `quality_silver`: a blocking check fails again on the same data; a retry only delays the failure.
  - `load_gold`: `usp_load_gold` rolls back the whole load on error (D67), so a retry is safe, but its errors (such as 50007) come from the data and repeat.
- **Alternatives considered:**
  - *One rule for all: timeout 1 hour, one retry only on the two bronze notebooks.* Fewer numbers to keep, and no false timeout with the full subset, but a stuck activity still uses up to an hour of capacity, and a transient Spark error in silver is not retried.
- **Consequences:**
  - A stuck activity stops in minutes instead of hours.
  - The values were set on the 5% sample and measured again on the full subset in step 11.1 (2026-12-23, `docs/metrics.md`): only `silver_openlibrary` no longer had three times its longest duration, so its timeout went from 20 to 40 minutes. The other activities take about the same time as on the sample.

## D88. `accept_row_changes` is a parameter of both pipelines

- **Status:** accepted (step 9.3, 2026-12-21)
- **Context:** `nb_quality_silver` has the parameter `accept_row_changes` (D77): with `True` a large change in the number of rows is only a warning, for a change made on purpose such as a larger sample. In `pl_load_gold` it was a fixed `false` in the Notebook activity, so a change made on purpose stopped the run and the value could be changed only by editing the pipeline.
- **Decision:** `accept_row_changes` is a boolean parameter, default `false`, of `pl_load_all` and of `pl_load_gold`. The legacy Invoke pipeline activity of `pl_load_all` passes it to `pl_load_gold`, and `pl_load_gold` passes it to `quality_silver` with the expression `@pipeline().parameters.accept_row_changes`.
- **Alternatives considered:**
  - *A parameter only in `pl_load_gold`.* Simpler, and the weekly run can never accept a change by mistake, but after a change made on purpose the run of `pl_load_all` stops at the checks and `pl_load_gold` must be run by hand: two procedures, one for the normal case and one for the exception.
- **Consequences:**
  - After a change made on purpose, the whole chain is run once from `pl_load_all` with `accept_row_changes` = true; the value is shown in the input of the run in the Monitoring hub.
  - The schedule (step 9.5) keeps the default `false`.
  - `nb_quality_silver` already refuses a value that is not a boolean, such as the text `"False"`: the type of the parameter must stay `bool` in both pipelines.

## D89. Failure alert with Activator on the job events of `pl_load_all`

- **Status:** accepted (step 9.4, 2026-12-21)
- **Context:** a blocking check already stops the load: `nb_quality_silver` fails, the *on success* dependency skips `load_gold` (D79), the child fails and the legacy Invoke pipeline activity, which waits for it, fails the parent. Nothing tells anyone: a failed weekly run is seen only by opening the Monitoring hub.
- **Decision:** an Activator item with one rule on the Fabric job events of `pl_load_all`: when a run ends with status Failed, it sends an email. The pipeline does not change.
- **Alternatives considered:**
  - *An Office 365 Outlook activity in `pl_load_all`*, run when `load_gold` is Failed or Skipped (two conditions on one activity are an OR, so one activity catches a failure anywhere upstream), followed by a Fail activity so that the run stays Failed instead of being reported as Succeeded once the failure is handled. The classic Data Factory pattern, with the run ID and the error in the message, but it needs an Outlook connection with a personal account: the problem of D83 (a manual step on every account, an ID that differs between workspaces, a tenant that may block it). It also sees only failures inside the chain of dependencies.
- **Consequences:**
  - No connection and no change to the pipelines; any failed run of `pl_load_all` is caught, whatever activity failed.
  - fabric-cicd 1.5.0 publishes Activator items (item type `Reflex`, `_items/_activator.py`) and `fab export` (CLI 1.9.0) supports them (`command_support.yaml`): the item is built in the interface, exported to `fabric/orchestration/` and deployed like the others. Whether the subscription to the job events is part of its definition is checked after the first export.
  - Activator uses some capacity also when no run fails: to be measured in `docs/metrics.md`.
  - The text of the message is less flexible than in a pipeline activity.

## D90. The alert recipient comes from an environment variable at deployment

- **Status:** accepted (step 9.4, 2026-12-21)
- **Context:** the definition of the Activator of D89 stores the email address of the recipient. The repository is public and holds no personal data; every item must still be in the repository and be published by `fab deploy`. fabric-cicd 1.5.0 can take a `replace_value` of `deploy/parameter.yml` from an environment variable, written `$ENV:<name>`, when the feature flag `enable_environment_variable_replacement` is on (`_parameter/_utils.py`).
- **Decision:** in the exported definition the address is replaced by the placeholder `alert-recipient@example.invalid`. A rule of `deploy/parameter.yml` replaces the placeholder with `$ENV:LDP_ALERT_EMAIL`, set in the terminal before `fab deploy`; the feature flag is added to `deploy/config.yml`.
- **Alternatives considered:**
  - *The Activator outside the repository, built by hand in every workspace from `docs/setup.md`.* Simpler, but `fab deploy` alone no longer rebuilds the project, and the alerts of the two workspaces can drift apart.
- **Consequences:**
  - No address in the repository; whoever rebuilds the project sets their own.
  - When a variable is not set, the deployment stops before publishing anything: fabric-cicd validates the parameter file and reports `Environment variable reference '$ENV:LDP_TENANT_ID' could not be resolved` (seen on 2026-12-22, in the review of phase 9; the first version of this decision said the opposite, without a test). `docs/setup.md` lists setting the variables as a step of every deployment, and a new alert is tested with a failing run.
  - After every `fab export` of the Activator, the real address must be replaced again with the placeholder before the commit.
  - The first export (2026-12-21) showed that the definition (`ReflexEntities.json`) holds the event source too: tenant ID, workspace ID and ID of `pl_load_all`, with the event type. fabric-cicd has no variable for the tenant, so the tenant ID gets the same treatment as the address: placeholder `tenant-id-placeholder`, replaced with `$ENV:LDP_TENANT_ID`. The workspace and the pipeline are replaced by rules with `$workspace.$id` and `$items.DataPipeline.pl_load_all.$id`; fabric-cicd publishes pipelines before Activators, so the pipeline exists when its ID is looked up.
  - The text of the email does not name the workspace (`A run of pl_load_all failed`): the same definition is deployed to both workspaces.

## D91. The schedule is a JSON file in the repository, applied by an idempotent script

- **Status:** accepted (step 9.5, 2026-12-22)
- **Context:** `pl_load_all` runs once a week (D85). In Fabric a schedule is not part of the item definition: it is an object of the job scheduler attached to the item, with its own ID. fabric-cicd 1.5.0 does not publish schedules, so `fab deploy` cannot create it. The Fabric CLI 1.9.0 has `fab job run-sch` (create), `run-update --id` (change), `run-rm` and `run-list --schedule`, but a second `run-sch` on the same item fails, and a change needs the schedule ID. The Job Scheduler REST API states that a start time in the past triggers a job immediately.
- **Decision:** the schedule of every scheduled item is described in `deploy/schedules.json` (type, days, times, time zone, end date). `deploy/schedule.py` applies it to the workspace of one environment of `deploy/config.yml`: it lists the schedules of the item with the CLI, creates one when there is none and updates it by its ID when there is one; `--enable` or `--disable` is required, so the state is always a choice. The start time is set by the script a few minutes after the moment it runs, never in the past. The time zone is UTC, like the notebook logs. `--test-minutes N` puts the next run N minutes ahead, to verify the schedule; the script is then run again without it.
- **Alternatives considered:**
  - *The JSON file and the `fab` commands written in `docs/setup.md`, with no script.* No code to maintain and only the official CLI, but a second `run-sch` fails, the ID is copied by hand at every change, and a start date copied from the document runs the pipeline at once as soon as it is in the past.
  - *The schedule set by hand in the interface and described in `docs/setup.md`.* What the DP-700 exam shows, but the schedule would be the only part of the project not in the repository.
- **Consequences:**
  - The script can be run any number of times: the item keeps one schedule with the configuration of the file. It refuses to choose when an item has more than one schedule (the API allows up to 20).
  - A schedule runs the pipeline with the default values of its parameters, so `force_openlibrary` and `accept_row_changes` stay `false` (D85, D88).
  - The schedule is a step after every deployment to a new workspace, and on another account the end date in `deploy/schedules.json` follows its own trial. A later `fab deploy` of the pipeline keeps the schedule (tried on 2026-12-22).
  - Runs start with the identity of whoever created the schedule.
  - With UTC the local time of the run moves by an hour with daylight saving time: harmless for a weekly batch.
  - Run on Monday between 02:55 and 03:00 UTC, the script sets the start after that day's 03:00, so the first run is the following Monday (review of phase 9).

## D92. The semantic model uses Direct Lake on the SQL endpoint of `wh_gold`

- **Status:** accepted (phase 10, before step 10.1, 2026-12-22)
- **Context:** `sm_literary` reads the star schema of `wh_gold` in Direct Lake (stack in `CLAUDE.md`). Fabric offers two variants of Direct Lake: on the SQL endpoint of a lakehouse or warehouse, and on OneLake. Both read the Delta files of the tables directly; they differ in the path to the tables and in what happens when a query cannot be served in Direct Lake. All of gold is in one item, and the answers to Q1-Q4 are views (D69).
- **Decision:** Direct Lake on the SQL endpoint of `wh_gold`. The model takes the list of tables and the permissions from the endpoint and reads the Delta files from OneLake.
- **Alternatives considered:**
  - *Direct Lake on OneLake.* The newer variant: it does not depend on the SQL endpoint, it can combine tables of several lakehouses and warehouses, and also Import tables, in one model, and it has no hidden fallback (a query that Direct Lake cannot serve fails). Its main advantage, several sources, does not apply to one warehouse; views are not supported, so Q1-Q4 could only be DAX measures; and its general availability was not verified when the choice was made.
- **Consequences:**
  - A query that Direct Lake cannot serve, for example on a view or beyond a guardrail of the capacity, falls back to DirectQuery on the endpoint: the result stays right but slower, without a message. The first export of the model (step 10.1, 2026-12-22) has no `directLakeBehavior` property in `model.tmdl`, so the model uses the default, Automatic: fallback is allowed. Every table partition is in `directLake` mode with the expression `DatabaseQuery`, `Sql.Database("<SQL endpoint>", "<Warehouse ID>")`.
  - The model could use the views of Q1-Q4; D94 chose DAX measures instead.
  - The model refers to `wh_gold` with an expression in its TMDL definition; the IDs it contains are replaced at deployment by rules of `deploy/parameter.yml` (D13), written after the first `fab export`.
  - One model reads from one item: enough while gold stays in `wh_gold`.

## D93. The semantic model and the report are built in the Fabric web editor and exported

- **Status:** accepted (phase 10, before step 10.1, 2026-12-22)
- **Context:** `sm_literary` (D92) and the report must be in the repository and be published by `fab deploy` (D11). They can be built in the Fabric web interface, or in Power BI Desktop saved as a Power BI project (PBIP), whose folders hold the TMDL definition of the model and the PBIR definition of the report. The laptop is a company laptop where heavy tools cannot be installed (`CLAUDE.md`).
- **Decision:** both items are built in the Fabric web interface, from the user's own browser: the model from `wh_gold` with relationships and DAX measures written in the web editor, the report in the browser. They are exported with `fab export` to `fabric/report/` and committed, as for the pipelines and the Activator.
- **Alternatives considered:**
  - *Power BI Desktop with a PBIP project.* The tool most job postings name for Power BI, with the files written straight into the repository (no export) and a richer DAX editor; but it must be installed on the company laptop, it is closer to the PL-300 exam than to DP-700, and whether `fab deploy` publishes its folders unchanged was not checked.
- **Consequences:**
  - Nothing to install; the same flow as the rest of the project (interface, `fab export`, commit, `fab deploy`).
  - Every change made in the interface needs a new export before the commit; the exported files are not edited by hand except for the rules of `deploy/parameter.yml`.
  - Some modelling features may be missing from the web editor: what is missing is recorded when it is met in step 10.1.
  - Whether `fab export` (CLI 1.9.0) and fabric-cicd 1.5.0 support the two item types is checked before the first export.

## D94. The semantic model holds only the star schema; Q1-Q4 are DAX measures

- **Status:** accepted (phase 10, before step 10.1, 2026-12-22)
- **Context:** the answers to Q1-Q4 are six views of `wh_gold` (D69), each already aggregated by one dimension. `sm_literary` reads `wh_gold` in Direct Lake on the SQL endpoint (D92), where a query on a view falls back to DirectQuery.
- **Decision:** the model holds the dimensions, the fact tables and `bridge_work_author`, not the views. The answers are DAX measures (reads, average rating, share available on Gutenberg and so on) that the report slices by author, decade or availability. The views stay in the Warehouse as the SQL reference of step 10.4.
- **Alternatives considered:**
  - *The six views as tables of the model.* Ready and verified numbers with almost no DAX, but every query on them falls back to DirectQuery, they are isolated tables that the dimensions do not filter, every new question needs a new view, and step 10.4 would compare a view with itself.
- **Consequences:**
  - Every query of the report stays in Direct Lake.
  - Step 10.4 compares two independent implementations, DAX on the model and SQL in the views: a difference shows an error in one of them.
  - The many-to-many relation between works and authors through `bridge_work_author` must be handled in the model (a bidirectional filter on the bridge or a measure that applies it); the choice is made in step 10.1.

## D95. The relationship between `dim_work` and `bridge_work_author` filters in both directions

- **Status:** accepted (step 10.1, 2026-12-22)
- **Context:** in `sm_literary` (D94) all relationships are many-to-one and filter from the one side to the many side. A filter on `dim_author` reaches `bridge_work_author`, but to reach the fact tables it must go from the bridge up to `dim_work`, against that direction.
- **Decision:** the relationship `bridge_work_author[work_sk]` (many) to `dim_work[work_sk]` (one) has the cross-filter direction set to both. All the other relationships filter in one direction.
- **Alternatives considered:**
  - *Every relationship in one direction, and `CROSSFILTER(bridge_work_author[work_sk], dim_work[work_sk], BOTH)` inside `CALCULATE` in the measures by author.* Follows the Microsoft guidance to limit bidirectional relationships and makes the crossing explicit, but a measure that forgets it shows the same number, the total, for every author, without any error.
- **Consequences:**
  - Every measure, also the ones added later, is filtered by the author with no extra code.
  - The rules of `docs/data-model.md` for works with several authors hold by themselves: by author, the events of a work count for each of its authors; the total row has no author filter and counts every event once.
  - There is one bidirectional path and `dim_date` does not touch the bridge, so the model has no ambiguous path. A second bidirectional relationship must be checked against this one.
  - A bidirectional relationship costs some query performance: not measurable on the sample, to be looked at in phase 11 if needed.

## D96. `sm_literary` is reframed explicitly at the end of `pl_load_gold`, with automatic updates off

- **Status:** accepted (step 10.2, 2026-12-22)
- **Context:** a refresh of a Direct Lake model copies only metadata (framing): it points every table of the model to the latest version of its Delta table, and queries then see the data as of that framing. The model setting "Keep your Direct Lake data up to date" (automatic updates, on by default, Refresh section of the model settings) reframes the model whenever Delta changes are detected, table by table. `usp_load_gold` loads all of gold in one transaction (D67), but the Delta logs of the Warehouse tables reach OneLake table by table, so an automatic framing during the load may see some tables new and others old. The page "Direct Lake overview" of Microsoft Learn (updated 2026-12-17) recommends leaving automatic updates on in general, and names disabling them to let an ETL process complete "before exposing any new data".
- **Decision:** automatic updates of `sm_literary` are turned off, and `pl_load_gold` reframes the model as its last step, only after `load_gold` succeeded. How the refresh is called (pipeline activity or notebook) is decided in D97.
- **Alternatives considered:**
  - *Automatic updates on (the default).* Nothing to build and the model follows gold by itself, but the moment of the framing is not controlled, a failure of the framing is not in the pipeline nor covered by the alert of D89, and after a non-recoverable error automatic updates stay suspended until an on-demand refresh.
- **Consequences:**
  - The report always shows a gold that passed the checks and loaded in full: when a blocking check or the load fails, the refresh does not run and the report keeps the last good frame.
  - The refresh is visible in the run of the pipeline and a failure fails `pl_load_all`, so the alert of D89 covers it.
  - The setting is not in the model definition: a `fab export` after turning it off changed no file of the model except the case of the endpoint host (2026-12-22). Turning it off is therefore a manual step in `docs/setup.md` (section 10), once per workspace; a `fab deploy` of the model keeps it as it is in the workspace (checked on 2026-12-22).
  - After every framing the first queries of the report reload the columns from OneLake, so they can be slower. Measured in step 10.3 (2026-12-23, `docs/metrics.md`): about 4 s against less than 0.2 s on the page Data quality, about 0.4 s against 0.2 s on By decade, no difference on Most read, for a reason not known.
  - A gold loaded by hand (the stored procedure run alone) is not shown in the report until a refresh.

## D97. `sm_literary` is refreshed by a notebook with semantic link

- **Status:** accepted (step 10.2, 2026-12-22)
- **Context:** D96 puts the refresh of `sm_literary` at the end of `pl_load_gold`. Data Factory has a *Semantic model refresh* activity; the page of Microsoft Learn (updated 2026-04-29) shows it needs a connection with credentials, chosen or created in its Settings tab. Semantic link (`sempy.fabric`) has `refresh_dataset`, which asks for a refresh of a semantic model with the identity the notebook runs with and returns the ID of the refresh request, and `get_refresh_execution_details`, which reads the state of that request.
- **Decision:** a Python notebook, `nb_refresh_semantic_model`, calls `refresh_dataset` on `sm_literary` in the workspace of the run, polls `get_refresh_execution_details` until the request ends, logs its duration and fails when it does not end as completed. It is the last activity of `pl_load_gold`, after `load_gold` on success.
- **Alternatives considered:**
  - *The Semantic model refresh activity.* Native to Data Factory, with tables and partitions to choose, *Wait on completion* on by default, and the activity most likely asked about in DP-700; but it needs a connection, the same problem as in D83 and D86: not an item of the workspace, so not in the repository, created by hand on every account, with an ID that differs between workspaces.
- **Consequences:**
  - No connection and no credential outside the repository: the project stays reproducible with `fab deploy` alone, as for D86.
  - One more Notebook activity, with the start of its session, in every run of `pl_load_gold`.
  - The pages read do not say which refresh type does the framing of a Direct Lake model; the notebook asks for `full`. On the first run (2026-12-22) the engine took about 5 s, so only metadata was refreshed (`docs/metrics.md`).
  - The pages read do not list the status values of a refresh request. The notebook follows the enhanced refresh API of Power BI, where `Unknown` means still running and `Completed` success; the first run read `Unknown` (`NotStarted`) and then `Completed`.

## D98. The data for the quality page of the report are copied into `wh_gold`

- **Status:** accepted (step 10.3, 2026-12-22)
- **Context:** the report of step 10.3 has a page on data and matching quality. Its data are in silver: the results of the checks in `lh_silver.quality.check_results` (D74) and the matched pairs, with their score and rule, in `lh_silver.dbo.work_book_links` (D59). `sm_literary` reads only `wh_gold` (D92), and a Power BI report is bound to one semantic model.
- **Decision:** `usp_load_gold` also loads two tables of `wh_gold`, in the same transaction as the star schema (D67): `dbo.check_result`, the results of the last run of the checks, and `dbo.work_book_link`, one row per matched pair with the surrogate key of its work. Both are emptied and filled again at every load, like the facts. `sm_literary` adds them: `work_book_link` is related to `dim_work`, `check_result` stands alone. Precision and recall of the matching are estimates read by hand (D60, D62), not data: on the page they are text, with the values of `docs/metrics.md`.
- **Alternatives considered:**
  - *A second semantic model on the SQL endpoint of `lh_silver`, with a report of its own.* Gold stays a pure star schema and the page would also see the runs that blocked the load; but a report is bound to one model, so two models and two reports instead of one page, more deployment rules, and the roadmap asks for one report.
  - *The whole history of the checks in gold instead of the last run.* It would show the trend over runs, but it needs DAX to pick the latest run in every visual, and on the sample there are only a few runs to compare.
- **Consequences:**
  - One model and one report, all in Direct Lake. The copy uses the cross-database queries of the Warehouse, already used to read silver.
  - In `sm_literary` (2026-12-22): relationship `work_book_link[work_sk]` to `dim_work[work_sk]`, many-to-one in one direction, so a filter on a decade or an author reaches the pairs through `dim_work` (and through the bridge of D95). Six measures: `Checks`, `Checks passed`, `Checks not passed`, `Last check run` on `check_result`; `Matched pairs`, `Average match score` on `work_book_link`.
  - Gold holds two operational tables beside the star schema; the log of the checks exists in two places, silver being the reference.
  - The page shows the checks of the run before the last successful load: a run stopped by a blocking check never reaches gold, so the failures are seen in the log of silver and in the alert of D89, not in the report. A load run by hand after a blocked run would show the failures of that run.
  - The last run is the one with the latest `checked_at`, which in `pl_load_gold` is the run of `quality_silver` just before `load_gold`.

## D99. The report refers to its semantic model by a relative path

- **Status:** accepted (step 10.3, 2026-12-23)
- **Context:** `definition.pbir` tells a report which semantic model it reads. `fab export` writes a connection string (`byConnection`) with the name of the development workspace and the ID of its `sm_literary`. Deployed unchanged to the main workspace, the report would keep reading the development model, and the numbers would look right, because the two workspaces hold the same data. Workspace names and IDs do not belong in the code either (`CLAUDE.md`).
- **Decision:** the repository holds a relative path (`byPath`, `../sm_literary.SemanticModel`). At deployment fabric-cicd 1.5.0 finds the model of that folder, writes its logical ID in a `byConnection` reference, and replaces it with the ID of the model in the target workspace.
- **Alternatives considered:**
  - *The connection of the export, with rules in `deploy/parameter.yml`.* Nothing to edit after an export, and the same method as notebooks and pipelines; but no variable of fabric-cicd gives the name of the target workspace, so the names would be written per environment there as well as in `deploy/config.yml`, and a rule that matches nothing raises no error: the report would silently stay on the development model.
- **Consequences:**
  - No rule in `deploy/parameter.yml` for the report, and nothing to change on another account. If the model is not in the repository, the deployment stops with an error.
  - `byPath` is also the form of the Power BI projects (PBIP) and of the Git integration.
  - `sm_literary` needs a real logical ID in `.platform`: fabric-cicd skips the all-zeros placeholder of the export, and the reference would stay at zeros. Both the model and the report have one now.
  - After every export of the report the path must be put back, and after every export of either item its logical ID (`docs/setup.md`).
  - The order is not a problem: fabric-cicd always publishes semantic models before reports.
  - Checked on 2026-12-23 by running the functions of fabric-cicd on the repository without publishing: the path is resolved to the model. Deployed to the development workspace on the same day: an export of the deployed report shows the connection to `sm_literary` of that workspace, and the four pages show their data. Deployed to the main workspace on the same day: the report shows the time of the run of `pl_load_gold` in main, so it reads the model of that workspace (`docs/metrics.md`).

## D100. The report groups the authors by name, not by key

- **Status:** accepted (step 10.4, 2026-12-23)
- **Context:** the views of Q1 and Q4 group by `author_key`, the report by `dim_author[name]`. In the sample four names have two keys each: for two of them the report adds up two different works in one row, for the other two it counts once a work listed under both keys (`docs/metrics.md`). Whether two keys are one person recorded twice in Open Library or two people is not known.
- **Decision:** the report keeps the name, and the difference is a known limit. The views, grouped by key, stay the exact reference.
- **Alternatives considered:**
  - *Group by key, with a label such as "David Gray (OL...)".* The same rows as SQL and no risk of adding up two people, but technical codes in the report, and an author recorded twice in Open Library appears twice.
- **Consequences:**
  - 465 rows in the table by author against 469 authors in the sample.
  - Counted again on the full subset (step 11.2, 2026-12-23): 121 names have more than one key, but none is among the 25 most read, so the choice is kept.
  - The charts of the works group by title in the same way; no title is shared among the works read in the sample.

## D101. The full subset is loaded in the development workspace first

- **Status:** accepted (phase 11, before step 11.1, 2026-12-23). Completes D15, which planned the full subset only in the main workspace.
- **Context:** phase 11 loads the full subset (`openlibrary_sample_percent` = 100 instead of 5), then measures and optimises. Memory, skew and timeouts at this volume are not known: every measure so far is on the 1% or 5% sample.
- **Decision:** the `dev` value set takes `openlibrary_sample_percent` = 100 on the feature branch. The `main` value set takes the same value before the pull request, when the pipeline works on the full volume. The default value set keeps 5.
- **Alternatives considered:**
  - *Full subset only in the main workspace* (D15). One heavy load instead of two, and a small and fast development workspace, but the first test at full volume would run on the good data, and every optimisation would need a merge before it can be measured.
- **Consequences:**
  - The code is tested at full volume before the merge, as D10 asks.
  - The heavy load runs twice and uses more of the trial capacity.
  - The first full load needs `accept_row_changes` = true, in both workspaces: the rows grow by more than 50% (D77). With no new dump it also needs `force_openlibrary` = true (D85).
  - Going back to the sample in the development workspace is a change of one value, but the MERGE then deletes the works outside the sample (D42), and the quality check needs `accept_row_changes` again.

## D102. A work with a criticism subject stays in the subset when its genre is fiction

- **Status:** accepted (step 11.1, 2026-12-23). Narrows the exclusion of D37.
- **Context:** D37 leaves out every work with a subject that contains `history and criticism` or `criticism and interpretation`, and accepted the loss of some annotated editions: 4 works on the 1% sample. On the full subset the rule leaves out 376 works, 3.6% of the works that pass the other rules before it, but they hold 43% of the "Already Read" entries, Pride and Prejudice and Alice's Adventures in Wonderland among them (`docs/metrics.md`). A likely reason: the subjects of a work collect those of all its editions, so the more a classic is studied, the more likely it gets a criticism subject. The error is not random: it hits the most read works, which are the answer to Q1.
- **Decision:** a work with a criticism subject stays in the subset when another of its subjects starts with `fiction` or `juvenile fiction` and does not itself contain the criticism. A novel has its genre as a subject (`Fiction`, `Fiction, general`), an essay the topic it is about (`English fiction`, `French fiction`).
- **Alternatives considered:**
  - *Remove the exclusion.* The simplest rule, and no novel is lost, but about 230 more works enter, mostly essays. They are almost never read, so Q1 would hardly change, but they are out of scope and change the number of works and the share on Gutenberg (Q4).
- **Consequences:**
  - 144 of the 376 works have such a subject, with 98.7% of the entries lost by D37. Measured after the change: 139 of them enter the subset, which goes from 10,032 to 10,171 works and from 40,969 to 76,165 entries of the reading log (`docs/metrics.md`).
  - It is a heuristic. Aesop's Fables and Vita nuova are still left out, and some essays enter: 3 of the 10 examples in the first log look like one from their title. The log counts the works kept by this rule, with some examples.
  - Works that are not fiction but have the subject `Fiction` in Open Library, such as The Art of War, are in the subset: an error of the source, not corrected by hand.

## D103. The failures are caused for real in the development workspace

- **Status:** accepted (step 11.3, 2026-12-23)
- **Context:** step 11.3 tests a source that is not available, a corrupted file, bad data and an interruption halfway. The questions are who notices the failure, what is left written and how the load starts again.
- **Decision:** each failure is caused by hand in the development workspace, on the real items: a wrong URL in the active value set of `vl_literary`, a truncated file and an incomplete catalogue in a more recent date folder of bronze, and a run of `pl_load_all` cancelled while it writes silver. The first three use Gutenberg, whose file is small.
- **Alternatives considered:**
  - *A notebook `nb_test_failures` with synthetic files.* Repeatable, and it does not touch the development data, but it tests the functions only, not the retries, the dependencies, the alert or the restart of the pipeline, and part of the logic would have to move from the notebooks to shared functions.
- **Consequences:**
  - The tests are manual: their steps and results are recorded in `docs/metrics.md`.
  - The test files are added to bronze in their own folders, never over an original file, and are removed after the test with the owner's confirmation.
  - The change of the URL is not saved in the repository: the next `fab deploy` from the branch puts the right value back.
  - The incomplete catalogue is expected to delete rows from silver (D42) until the right file is loaded again.
