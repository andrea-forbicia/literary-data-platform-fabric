# Architecture

## Flow

```mermaid
flowchart LR
    subgraph SRC["Public sources"]
        PG["Project Gutenberg<br/>catalogue CSV.gz"]
        OL["Open Library<br/>4 monthly dumps, txt.gz"]
    end

    subgraph FAB["Microsoft Fabric workspace"]
        subgraph PIPE["Data Factory pipeline"]
            ING["Ingestion<br/>Python notebooks"]
            CLEAN["Cleaning<br/>PySpark notebooks"]
            LINK["Source linking<br/>PySpark notebook"]
            DQ{"Quality<br/>checks"}
            MODEL["Star schema load<br/>T-SQL"]
        end

        subgraph ONE["OneLake"]
            BRONZE[("Bronze: lh_bronze<br/>Files area<br/>original files + manifest")]
            SILVER[("Silver: lh_silver<br/>Delta tables<br/>clean data + links")]
            GOLD[("Gold: wh_gold<br/>Warehouse<br/>star schema")]
            LOG[("Quality log<br/>Delta table")]
        end

        SM["Semantic model<br/>Direct Lake"]
        REP["Power BI report"]
    end

    PG --> ING
    OL --> ING
    ING --> BRONZE
    BRONZE --> CLEAN --> SILVER
    SILVER --> LINK -->|links with score| SILVER
    SILVER --> DQ
    DQ -->|results| LOG
    DQ -->|passed| MODEL --> GOLD
    DQ -->|blocking error| STOP["Pipeline stops,<br/>gold keeps the last good data"]
    GOLD --> SM --> REP
```

## Layers

| Layer | Content | Fabric item | Written by | Guarantee |
| --- | --- | --- | --- | --- |
| Bronze | Original files, unchanged, in `Files/<source>/<date>/` (D16), with a `_manifest.json` per folder (D18) | `lh_bronze`, Files area | Python notebooks `nb_bronze_openlibrary` and `nb_bronze_gutenberg`, with the shared rules of `nb_bronze_common` (D7, D17) | What the source published can always be read again, and a rerun downloads nothing twice |
| Silver | Typed tables, deduplicated where a key exists, subset applied, links between the two sources | `lh_silver`, Delta tables | PySpark notebooks `nb_staging_openlibrary`, `nb_silver_openlibrary` and `nb_silver_gutenberg`, with the shared MERGE of `nb_silver_common` (D45), tested by `nb_test_silver_merge` (D43), the linking of the two sources in `nb_silver_linking`, whose samples for precision and recall are drawn by `nb_test_linking` (D60, D62), and whose text rules are tested by `nb_test_normalize`, and the quality checks of `nb_quality_silver`, logged in the schema `quality` (D71, D74): MERGE, or full overwrite for ratings and reading log (D3) and for the links (D59) | A rerun creates no duplicates |
| Gold | Star schema that answers Q1-Q4 of `docs/requirements.md` | `wh_gold`, Warehouse | T-SQL stored procedures, run by `usp_load_gold` in one transaction (D64, D67) | A failed load leaves the last good data; the pipeline `pl_load_gold` loads it only after the blocking checks pass (D79) |
| Serving | Relationships and DAX measures, report of four pages (`docs/data-model.md`, Semantic model and report) | `sm_literary` in Direct Lake (D92), `rpt_literary` | Built in the web editor (D93); the model is refreshed by `nb_refresh_semantic_model` (D97) | Same numbers as the SQL views on gold (step 10.4), except for authors with the same name (D100) |

## Reasons

- **One item per layer, in the same workspace** (D5 in `docs/decisions.md`). Permissions and SQL endpoints are separate for each layer.
- **Two copies of the workspace** (D10): the main one is deployed from `main`, the development one from the feature branch and works on the sample. Both are deployed with the Fabric CLI (D11). The diagram shows one of them.
- **The date folder is the date of the data, not of the run.** Open Library: the date in the dated file name behind the `_latest` redirect; Gutenberg: the `Last-Modified` of the catalogue (D20). A rerun finds the same folder and skips the files already there; a new monthly dump gets a new folder, so bronze keeps the history.
- **Bronze is complete, the sample is taken in silver** (D19): every file is downloaded once, and phase 11 changes only silver.
- **Bronze keeps files, not tables.** The Gutenberg mirror only serves the current catalogue: if a cleaning rule is wrong, the original file is the only way to rebuild silver. Keeping the files also separates a download problem from a parsing problem.
- **The links live in silver.** They are integrated data, not a report model. Gold only reads the result, so the matching rule can change without changing the star schema.
- **The checks run before gold is written.** A blocking error stops the pipeline and the report keeps showing the last good data: old but correct is better than new but wrong. The gate is an *on success* dependency between the notebook of the checks and the procedure that loads gold (D79); the procedures of gold also stop on an empty source, as a second line. The list of the checks is in `docs/data-model.md`.
- **Spark up to silver, T-SQL for gold** (D6). Raw files and JSON need Spark; the dimensional model uses identity columns, MERGE and transactions over several tables.
- **Gold reads silver through the SQL analytics endpoint of `lh_silver`**, which can lag behind a Spark write. `pl_load_gold` refreshes it with `nb_refresh_silver_endpoint` after the checks and before loading gold (D86).
- **Direct Lake reads the gold Delta tables from OneLake**, without copying the data into the model as Import does. A refresh only points the model to the latest version of the tables; `pl_load_gold` does it as its last step, so the report never shows a gold loaded in part (D96).
- **Shared parameters are in a variable library** (D8): source URLs, paths, subset and sample size. Notebooks and pipeline read the same values.
- **Git holds the definitions, not the data.** Notebooks, pipeline, semantic model and report are in the repository; the data is recreated by running the pipeline.

## Orchestration

Two pipelines in the folder `orchestration` (phase 9). `pl_load_all` is the only scheduled one: it runs the whole flow once a week and calls `pl_load_gold` as a child (D80), which can also be run alone to reload gold.

```mermaid
flowchart LR
    SCHED(["Weekly schedule<br/>Monday 03:00 UTC (D91)"]) --> ALL

    subgraph ALL["pl_load_all"]
        BOL["bronze_openlibrary"] --> IF{"new_openlibrary_dump<br/>new dump or<br/>force_openlibrary? (D85)"}
        IF -->|true| STG["staging_openlibrary"] --> SOL["silver_openlibrary"]
        IF -->|false| SKIP["nothing"]
        BPG["bronze_gutenberg"] --> SPG["silver_gutenberg"]
        IF --> LNK["silver_linking"]
        SPG --> LNK
        LNK --> INV["load_gold<br/>Invoke pipeline (legacy)"]
    end

    subgraph GOLDP["pl_load_gold"]
        QS["quality_silver"] --> REF["refresh_silver_endpoint (D86)"] --> SP["load_gold<br/>usp_load_gold"] --> SMR["refresh_semantic_model (D96, D97)"]
    end

    INV -->|"waits; passes accept_row_changes (D88)"| QS
    ALL -.->|"run Failed: job event ItemJobFailed"| ACT["act_load_all_failure<br/>Activator: email (D89)"]
```

- Every arrow between activities is an *on success* dependency: a failed activity stops everything after it, and a failed child fails the parent. A blocking quality check therefore stops the load before gold (D79), and gold keeps the last good data.
- `silver_linking` waits for the If Condition, not for `silver_openlibrary`: the If Condition succeeds when the branch it ran succeeds, also when it ran nothing.
- The two bronze notebooks have no dependency and start together.
- One Notebook activity per notebook (D81), each with its own Spark session (D82), timeout and retry (D87).
- Parameters of `pl_load_all`: `force_openlibrary` (reload Open Library without a new dump) and `accept_row_changes` (accept a large change in the number of rows for one run, D77), both `false` by default. The schedule uses the defaults.
- The schedule is not part of the pipeline definition: it is a job scheduler object of the item, written in `deploy/schedules.json` and applied by `deploy/schedule.py` after a deployment (D91).
- The alert does not change the pipelines: Activator listens to the job events of `pl_load_all` and sends one email per failed run, when the run ends (D89, D90).
- Measured durations on the 5% sample (`docs/metrics.md`): about 12 minutes without a new Open Library dump, about 23 minutes with Open Library reloaded.

## Deployment

The repository is the only source of the Fabric items (D11). `fab deploy` (Fabric CLI 1.9.0, fabric-cicd 1.5.0) publishes the `fabric/` folder to a workspace; changes made in the Fabric interface come back with `fab export` or, where the CLI cannot export, with the REST API. Workspace folders follow the folders of the repository. Items are matched by name and type: a deployment updates an existing item, and creates it only when it is missing.

| Item | Back to the repository | What a deployment publishes | Notes |
|---|---|---|---|
| Lakehouse | Not exportable: definition written by hand (D12) | An empty shell: no tables, no files | Schemas are enabled only when the deployment creates the lakehouse (`defaultSchema` in `lakehouse.metadata.json`). Tried in step 3.6. |
| SQL analytics endpoint | Not in the repository | Created by Fabric with its lakehouse | Tried in step 3.6. |
| Warehouse | Not exportable: REST API `getDefinition`, SQL database project (D14) | The tables, views and procedures of the project, with the feature flag `enable_warehouse_definition_publish` | A change that could lose data stops the deployment while the table holds rows. An object changed by hand goes back to the version of the project; one removed from the project is not dropped. Tried in step 3.6 and in phase 7. |
| Notebook | `fab export --format .py` | The cells and the metadata; default lakehouse IDs replaced by `deploy/parameter.yml` (D13) | A blank markdown line is `# ` with a trailing space. Tried in steps 3.5 and 3.6. |
| Variable library | `fab export` (the output folder must exist) | The variables and the value sets; the active one is the set named like the target environment (`dev`, `main`), otherwise the default set (D15) | The active value set is not in the definition. A pure Python notebook reads it with `notebookutils.variableLibrary`. Tried in step 3.7. |
| Data pipeline | `fab export` | The activities; pipelines that call other pipelines are published in dependency order. The IDs of the notebooks, of the Warehouse and of the workspace, and the SQL endpoint of the Warehouse, are replaced by `deploy/parameter.yml` | The export writes `logicalId` as all zeros: give it a new GUID. Tried in step 8.6 with `pl_load_gold`. A child pipeline is referred to by its logical ID (D84), tried in step 9.1. The schedule is not published: `deploy/schedule.py` applies it (D91). |
| Activator | `fab export` | The rule and its event source; recipient and tenant ID come from environment variables, workspace and pipeline IDs from `deploy/parameter.yml` (D90) | After an export, put the placeholders back in place of the real address and tenant ID. Tried in step 9.4. |
| Semantic model | `fab export` | The model definition (TMDL), without data; the SQL endpoint and the ID of `wh_gold` in its expression are replaced by `deploy/parameter.yml` | The export writes the endpoint host in upper or lower case: one rule for each. The setting of automatic updates is not in the definition: turned off by hand (D96). Tried in steps 10.1 and 10.2. |
| Report | `fab export` | The report; a reference to a model of the repository is rewritten to the model of the target workspace | The export writes a connection to the source workspace: put back the relative path to the model (`byPath`) and the logical IDs of the report and of the model (D99). Tried in step 10.3 in the development workspace. |

What a deployment never does: copy data, remove items that are not in the repository (`unpublish.skip: true`), or run anything. Publish order: variable library, Warehouse, lakehouses, notebooks, semantic model, report, pipelines, Activator.
