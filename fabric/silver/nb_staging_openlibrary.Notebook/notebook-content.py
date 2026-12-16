# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "f8061942-c7ba-459b-8153-01f8b0ce19ea",
# META       "default_lakehouse_name": "lh_silver",
# META       "default_lakehouse_workspace_id": "16835d1c-c0af-4ac3-acbd-8338d6304cf7",
# META       "known_lakehouses": [
# META         {
# META           "id": "f8061942-c7ba-459b-8153-01f8b0ce19ea"
# META         }
# META       ]
# META     }
# META   }
# META }

# MARKDOWN ********************

# # nb_staging_openlibrary
#
# Copies the Open Library dumps of the bronze layer to Delta tables of the schema `staging` of `lh_silver` (phase 5, step 5.2.1). It runs once per snapshot; `nb_silver_openlibrary` cleans the copy (D33).
#
# - **Input:** the dumps named in `openlibrary_dump_names` of `vl_literary`, as `ol_dump_<name>_<date>.txt.gz` in the most recent date folder of `Files/openlibrary/` of `lh_bronze`, read through a OneLake path built at run time from the IDs of the workspace and of `lh_bronze` (D22).
# - **Output:** one table per dump in the schema `staging` of the default lakehouse, `lh_silver`, for example `staging.ol_works_raw` (D28).
#
# Staging rules:
#
# - a gzip file cannot be split, so Spark reads each dump with a single task; the copy is read in parallel by `nb_silver_openlibrary` (D28);
# - every dump is copied completely: the development sample is taken by `nb_silver_openlibrary`, when it reads `staging` (D29);
# - each dump is read as text, one row per line, and the line is split on tabs into the columns of `docs/dataset.md`, all as text. The split stops at the last expected column, so extra tabs stay in the last column instead of being lost; a line with fewer fields gets a null last column and is counted with a warning;
# - every row gets the date of its snapshot in the column `snapshot`, written in the same transaction as the data, so the readers of `staging` know which dump they read (D33);
# - the JSON of works and authors stays as text: it is read by `nb_silver_openlibrary`;
# - each dump is repartitioned into one partition per 128 MB of compressed file, at least one (D30);
# - every table is rewritten at every run (overwrite), schema included: `staging` is a copy that can be rebuilt from bronze at any time, and its columns come from `DUMP_COLUMNS` (D28).

# CELL ********************

import logging
import math
import re
import time

import notebookutils
from pyspark.sql import functions as F

BRONZE_LAKEHOUSE = "lh_bronze"  # same name in every workspace: the deployment creates it (D22)
DATE_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")  # date folders of bronze (D16)
STAGING_SCHEMA = "staging"      # Delta copy of the dumps, in the default lakehouse, lh_silver (D28)

BYTES_PER_PARTITION = 128 * 1024 * 1024  # of compressed file (D30)

# Columns of each dump, in the order of the file (docs/dataset.md). Files are tab-separated, without a header.
DUMP_COLUMNS = {
    "ratings": ["work_key", "edition_key", "rating", "rating_date"],
    "reading-log": ["work_key", "edition_key", "shelf", "log_date"],
    "authors": ["type", "key", "revision", "last_modified", "json"],
    "works": ["type", "key", "revision", "last_modified", "json"],
}


def get_logger(name: str) -> logging.Logger:
    """Return a logger that prints every line once."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False  # Fabric already configures the root logger: avoid printing every line twice
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


def bronze_path(workspace_id: str, lakehouse_id: str, relative_path: str) -> str:
    """OneLake path of a file of lh_bronze, from IDs only: OneLake does not accept IDs and names mixed (D22)."""
    return f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{lakehouse_id}/{relative_path}"


def latest_date_folder(folder: str) -> str:
    """Name of the most recent date folder: ISO dates sort as text."""
    dates = sorted(item.name.rstrip("/") for item in notebookutils.fs.ls(folder)
                   if item.isDir and DATE_FOLDER.fullmatch(item.name.rstrip("/")))
    if not dates:
        raise FileNotFoundError(f"No date folder in {folder}: run nb_bronze_openlibrary first")
    return dates[-1]


def staging_table(dump_name: str) -> str:
    """Name of the staging table of a dump, for example staging.ol_reading_log_raw."""
    return f"{STAGING_SCHEMA}.ol_{dump_name.replace('-', '_')}_raw"


def copy_dump_to_staging(path: str, size: int, columns: list, snapshot: str, table: str,
                         logger: logging.Logger) -> None:
    """Copy one gzip dump to a Delta table of staging, one row per line, columns as text (step 5.2.1)."""
    partitions = max(1, math.ceil(size / BYTES_PER_PARTITION))  # D30
    started = time.monotonic()

    # The text reader has a fixed schema (one string column, value): nothing is inferred.
    # limit=len(columns): the last column keeps any extra tab instead of losing the rest of the line.
    fields = F.split(F.col("value"), "\t", len(columns))
    lines = spark.read.text(path).select(*[F.get(fields, i).alias(name) for i, name in enumerate(columns)],
                                         F.lit(snapshot).cast("date").alias("snapshot"))  # D33

    # The gzip file is read once, by a single task; repartition spreads the rows before the write.
    # overwriteSchema: staging can be rebuilt from bronze, and its columns follow DUMP_COLUMNS (D28).
    (lines.repartition(partitions).write.format("delta").mode("overwrite")
     .option("overwriteSchema", "true").saveAsTable(table))
    logger.info("%s written in %.1f s, from %s bytes in %s partitions", table, time.monotonic() - started, size, partitions)

    # Counts on the Delta copy, read in parallel: reading the gzip again would take as long as the copy.
    counts = spark.table(table).agg(
        F.count(F.lit(1)).alias("rows"),
        F.sum(F.when(F.col(columns[-1]).isNull(), 1).otherwise(0)).alias("short_lines"),
    ).first()
    detail = spark.sql(f"DESCRIBE DETAIL {table}").first()
    logger.info("%s: %s rows, %s files, %s bytes", table, counts["rows"], detail["numFiles"], detail["sizeInBytes"])
    if counts["short_lines"]:
        examples = [row[columns[0]] for row in spark.table(table).filter(F.col(columns[-1]).isNull()).limit(5).collect()]
        logger.warning("%s: %s lines with fewer than %s fields, kept with nulls, for example %s",
                       table, counts["short_lines"], len(columns), examples)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

logger = get_logger("nb_staging_openlibrary")

context = notebookutils.runtime.context
variables = notebookutils.variableLibrary.getLibrary("vl_literary")
logger.info("Workspace %s (%s), default lakehouse %s, vl_literary.environment = %s",
            context["currentWorkspaceName"], context["currentWorkspaceId"],
            context["defaultLakehouseName"], variables.environment)

workspace_id = context["currentWorkspaceId"]
bronze_id = notebookutils.lakehouse.get(BRONZE_LAKEHOUSE, workspace_id)["id"]  # looked up by name in this workspace
logger.info("%s has ID %s", BRONZE_LAKEHOUSE, bronze_id)

source_folder = bronze_path(workspace_id, bronze_id, variables.bronze_openlibrary_path)  # .../Files/openlibrary
snapshot = latest_date_folder(source_folder)
dump_names = [name.strip() for name in variables.openlibrary_dump_names.split(",") if name.strip()]

# Every dump of the run must come from the same monthly snapshot: a missing file stops the run before any copy.
files = {item.name: item.size for item in notebookutils.fs.ls(f"{source_folder}/{snapshot}") if not item.isDir}
expected = {name: f"ol_dump_{name}_{snapshot}.txt.gz" for name in dump_names}
missing = [file_name for file_name in expected.values() if file_name not in files]
if missing:
    raise FileNotFoundError(f"Snapshot {snapshot} misses {missing}: run nb_bronze_openlibrary first")
unknown = [name for name in dump_names if name not in DUMP_COLUMNS]
if unknown:
    raise ValueError(f"No columns defined for the dumps {unknown}: add them to DUMP_COLUMNS")
logger.info("Snapshot %s: %s", snapshot, ", ".join(expected.values()))

# Write settings of the session: they change the number and size of the files written (D30).
for key in ["spark.microsoft.delta.optimizeWrite.enabled", "spark.sql.parquet.vorder.default"]:
    logger.info("%s = %s", key, spark.conf.get(key, "not set"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.1: Delta copy of every dump in staging (D28, D29, D30), smallest first as in vl_literary.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {STAGING_SCHEMA}")

for name in dump_names:
    file_name = expected[name]
    copy_dump_to_staging(f"{source_folder}/{snapshot}/{file_name}", files[file_name],
                         DUMP_COLUMNS[name], snapshot, staging_table(name), logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
