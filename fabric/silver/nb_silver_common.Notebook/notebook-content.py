# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   }
# META }

# MARKDOWN ********************

# # nb_silver_common
# 
# Functions shared by the notebooks of the silver layer (D45). It is not run on its own: `nb_silver_gutenberg`, `nb_silver_openlibrary` and `nb_test_silver_merge` include it with `%run nb_silver_common`, so the functions are defined in the session of that notebook and use its default lakehouse, `lh_silver`.
# 
# - **Input:** none.
# - **Output:** none; it only defines functions and constants.
# 
# Load rules (steps 5.3.1 and 5.3.2, D38 to D42, D46):
# 
# - the MERGE is written with the Delta Python API, and a table that does not exist is created empty first, so the first load is a MERGE too (D38);
# - a matched row is updated only when the update condition holds: a higher revision, a null one, or the same revision with a column that differs, for Open Library (D40, D46); a column that differs with the null-safe equality `<=>` for Gutenberg (D41). Without a condition, matched rows are left as they are;
# - every MERGE deletes the rows that the source no longer holds (D39, D42), and an empty source stops the run instead of emptying the table;
# - the counts of the MERGE are read from the Delta history of the table, from the most recent `MERGE` commit after the version read before the MERGE, so a commit written right after it (for example an `OPTIMIZE` of auto compaction) is not taken for it (D48); they are logged and returned. A MERGE that changes no row writes no new version.

# CELL ********************

import logging

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

# A matched row is updated when the source has a higher revision, or when one of the two is unknown (D40).
# Without the IS NULL tests, a comparison with null gives null, which the MERGE treats as false.
NEWER_REVISION = "s.revision > t.revision OR s.revision IS NULL OR t.revision IS NULL"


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


def changed_condition(columns: list) -> str:
    """MERGE condition true when at least one of the columns differs between source and target (D41).

    <=> is the null-safe equality: NULL <=> NULL is true, while NULL = NULL is null. With =, a row with a null
    column would count as changed at every run, and a value turned null would not count as a change.
    """
    return "NOT (" + " AND ".join(f"s.{column} <=> t.{column}" for column in columns) + ")"


def revision_condition(columns: list) -> str:
    """MERGE condition of Open Library: a newer or unknown revision, or the same revision with a column changed (D46).

    The same revision with different columns happens when a rule of silver changes (for example the year rule of
    D34): without this part, the rows already loaded would keep the values of the old rule. A lower revision is
    never applied. columns are the compared columns: every column except the key and the revision.
    """
    return f"({NEWER_REVISION}) OR (s.revision = t.revision AND {changed_condition(columns)})"


def latest_revision(df: DataFrame, key_column: str, name: str, logger: logging.Logger) -> DataFrame:
    """One row per key: the highest revision, then the latest last_modified (D40).

    A MERGE stops with an error when two source rows match the same target row, so the source is deduplicated
    first. NULLS LAST makes a row with a known revision win over one without. The result is cached.
    """
    order = Window.partitionBy(key_column).orderBy(F.col("revision").desc_nulls_last(),
                                                   F.col("last_modified").desc_nulls_last())
    latest = (df.withColumn("rank", F.row_number().over(order))
              .filter(F.col("rank") == 1)
              .drop("rank")
              .cache())
    total, kept = df.count(), latest.count()
    if total != kept:
        logger.warning("%s: %s rows for %s keys, older revisions of the same key dropped", name, total, kept)
    else:
        logger.info("%s: %s rows, one per key", name, kept)
    return latest


def merge_table(source: DataFrame, table: str, keys: list, logger: logging.Logger,
                update_condition: str = None) -> dict:
    """MERGE of source into a Delta table on its key, with the Delta Python API (D38); returns its counts.

    The table is created empty when it does not exist, so the first load is a MERGE where every row is an insert.
    update_condition limits the update of matched rows (D40, D41); without it, matched rows are left as they are.
    The rows of the table that the source no longer holds are deleted (D39, D42). A MERGE that deletes would
    empty the table with an empty source, so an empty source stops the run.
    A null key never matches, so its row would be inserted again at every run: the source must have none.
    A source column missing from the table makes the MERGE fail: the schema is not changed silently.
    The counts come from the most recent MERGE commit after the version read before it, not from the last commit:
    a commit that Delta writes right after the MERGE, such as an OPTIMIZE of auto compaction, has no MERGE metrics
    (D48). No MERGE commit means that the MERGE changed no row.
    """
    if source.isEmpty():
        raise ValueError(f"{table}: empty source, the MERGE would delete every row (D42)")
    DeltaTable.createIfNotExists(spark).tableName(table).addColumns(source.schema).execute()
    before = DeltaTable.forName(spark, table).history(1).first()["version"]

    condition = " AND ".join(f"t.{key} = s.{key}" for key in keys)
    merge = DeltaTable.forName(spark, table).alias("t").merge(source.alias("s"), condition)
    if update_condition:
        merge = merge.whenMatchedUpdateAll(condition=update_condition)
    merge.whenNotMatchedInsertAll().whenNotMatchedBySourceDelete().execute()

    merges = (DeltaTable.forName(spark, table).history()
              .filter((F.col("version") > before) & (F.col("operation") == "MERGE"))
              .orderBy(F.desc("version")).limit(1).collect())
    rows = spark.table(table).count()
    if not merges:
        logger.info("%s: the MERGE wrote no new version, %s rows in the table", table, rows)
        return {"version": None, "inserted": 0, "updated": 0, "deleted": 0, "rows": rows}
    last = merges[0]
    metrics = last["operationMetrics"]
    counts = {"version": last["version"], "rows": rows,
              **{name: int(metrics.get(metric, 0)) for name, metric in [("inserted", "numTargetRowsInserted"),
                                                                        ("updated", "numTargetRowsUpdated"),
                                                                        ("deleted", "numTargetRowsDeleted")]}}
    logger.info("%s: %s version %s, %s source rows, %s inserted, %s updated, %s deleted; %s rows in the table",
                table, last["operation"], last["version"], metrics.get("numSourceRows"),
                counts["inserted"], counts["updated"], counts["deleted"], rows)
    return counts

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
