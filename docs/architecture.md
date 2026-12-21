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
| Serving | Measures and relationships, report | Semantic model in Direct Lake, Power BI report | - | Same numbers as the SQL queries on gold |

## Reasons

- **One item per layer, in the same workspace** (D5 in `docs/decisions.md`). Permissions and SQL endpoints are separate for each layer.
- **Two copies of the workspace** (D10): the main one is deployed from `main`, the development one from the feature branch and works on the sample. Both are deployed with the Fabric CLI (D11). The diagram shows one of them.
- **The date folder is the date of the data, not of the run.** Open Library: the date in the dated file name behind the `_latest` redirect; Gutenberg: the `Last-Modified` of the catalogue (D20). A rerun finds the same folder and skips the files already there; a new monthly dump gets a new folder, so bronze keeps the history.
- **Bronze is complete, the sample is taken in silver** (D19): every file is downloaded once, and phase 11 changes only silver.
- **Bronze keeps files, not tables.** The Gutenberg mirror only serves the current catalogue: if a cleaning rule is wrong, the original file is the only way to rebuild silver. Keeping the files also separates a download problem from a parsing problem.
- **The links live in silver.** They are integrated data, not a report model. Gold only reads the result, so the matching rule can change without changing the star schema.
- **The checks run before gold is written.** A blocking error stops the pipeline and the report keeps showing the last good data: old but correct is better than new but wrong. The gate is an *on success* dependency between the notebook of the checks and the procedure that loads gold (D79); the procedures of gold also stop on an empty source, as a second line. The list of the checks is in `docs/data-model.md`.
- **Spark up to silver, T-SQL for gold** (D6). Raw files and JSON need Spark; the dimensional model uses identity columns, MERGE and transactions over several tables.
- **Gold reads silver through the SQL analytics endpoint of `lh_silver`**, which can lag behind a Spark write. The pipeline must refresh it before loading gold.
- **Direct Lake reads the gold Delta tables from OneLake**, without copying the data into the model as Import does.
- **Shared parameters are in a variable library** (D8): source URLs, paths, subset and sample size. Notebooks and pipeline read the same values.
- **Git holds the definitions, not the data.** Notebooks, pipeline, semantic model and report are in the repository; the data is recreated by running the pipeline.

## Deployment

The repository is the only source of the Fabric items (D11). `fab deploy` (Fabric CLI 1.9.0, fabric-cicd 1.5.0) publishes the `fabric/` folder to a workspace; changes made in the Fabric interface come back with `fab export` or, where the CLI cannot export, with the REST API. Workspace folders follow the folders of the repository. Items are matched by name and type: a deployment updates an existing item, and creates it only when it is missing.

| Item | Back to the repository | What a deployment publishes | Notes |
|---|---|---|---|
| Lakehouse | Not exportable: definition written by hand (D12) | An empty shell: no tables, no files | Schemas are enabled only when the deployment creates the lakehouse (`defaultSchema` in `lakehouse.metadata.json`). Tried in step 3.6. |
| SQL analytics endpoint | Not in the repository | Created by Fabric with its lakehouse | Tried in step 3.6. |
| Warehouse | Not exportable: REST API `getDefinition`, SQL database project (D14) | The tables, views and procedures of the project, with the feature flag `enable_warehouse_definition_publish` | A change that could lose data stops the deployment while the table holds rows. An object changed by hand goes back to the version of the project; one removed from the project is not dropped. Tried in step 3.6 and in phase 7. |
| Notebook | `fab export --format .py` | The cells and the metadata; default lakehouse IDs replaced by `deploy/parameter.yml` (D13) | A blank markdown line is `# ` with a trailing space. Tried in steps 3.5 and 3.6. |
| Variable library | `fab export` (the output folder must exist) | The variables and the value sets; the active one is the set named like the target environment (`dev`, `main`), otherwise the default set (D15) | The active value set is not in the definition. A pure Python notebook reads it with `notebookutils.variableLibrary`. Tried in step 3.7. |
| Data pipeline | `fab export` | The activities; pipelines that call other pipelines are published in dependency order. The IDs of the notebooks, of the Warehouse and of the workspace, and the SQL endpoint of the Warehouse, are replaced by `deploy/parameter.yml` | The export writes `logicalId` as all zeros: give it a new GUID. Tried in step 8.6 with `pl_load_gold`. |
| Semantic model | `fab export` | The model definition, without data | Connections can be bound per environment in `deploy/parameter.yml`. Not tried yet (phase 10). |
| Report | `fab export` | The report; a reference to a model of the repository is rewritten to the model of the target workspace | Not tried yet (phase 10). |

What a deployment never does: copy data, remove items that are not in the repository (`unpublish.skip: true`), or run anything. Publish order: variable library, Warehouse, lakehouses, notebooks, semantic model, report, pipeline.
