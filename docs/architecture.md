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
| Bronze | Original files, unchanged, one folder per source and date, with a manifest | `lh_bronze`, Files area | Ingestion notebooks (D7) | What the source published can always be read again |
| Silver | Typed tables, deduplicated where a key exists, subset applied, links between the two sources | `lh_silver`, Delta tables | PySpark notebooks: MERGE, or full overwrite for ratings and reading log (D3) | A rerun creates no duplicates |
| Gold | Star schema that answers Q1-Q4 of `docs/requirements.md` | `wh_gold`, Warehouse | T-SQL | Only data that passed the blocking checks |
| Serving | Measures and relationships, report | Semantic model in Direct Lake, Power BI report | - | Same numbers as the SQL queries on gold |

## Reasons

- **One item per layer, in the same workspace** (D5 in `docs/decisions.md`). Permissions and SQL endpoints are separate for each layer.
- **Two copies of the workspace** (D10): the main one is deployed from `main`, the development one from the feature branch and works on the sample. Both are deployed with the Fabric CLI (D11). The diagram shows one of them.
- **Bronze keeps files, not tables.** The Gutenberg mirror only serves the current catalogue: if a cleaning rule is wrong, the original file is the only way to rebuild silver. Keeping the files also separates a download problem from a parsing problem.
- **The links live in silver.** They are integrated data, not a report model. Gold only reads the result, so the matching rule can change without changing the star schema.
- **The checks run before gold is written.** A blocking error stops the pipeline and the report keeps showing the last good data: old but correct is better than new but wrong.
- **Spark up to silver, T-SQL for gold** (D6). Raw files and JSON need Spark; the dimensional model uses identity columns, MERGE and transactions over several tables.
- **Gold reads silver through the SQL analytics endpoint of `lh_silver`**, which can lag behind a Spark write. The pipeline must refresh it before loading gold.
- **Direct Lake reads the gold Delta tables from OneLake**, without copying the data into the model as Import does.
- **Shared parameters are in a variable library** (D8): source URLs, paths, subset and sample size. Notebooks and pipeline read the same values.
- **Git holds the definitions, not the data.** Notebooks, pipeline, semantic model and report are in the repository; the data is recreated by running the pipeline.
