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

# # nb_quality_silver
# 
# Checks the quality of the silver tables before gold is loaded (phase 8, D71), and stops with an error when a blocking check fails.
# 
# - **Input:** `dbo.ol_works`, `dbo.ol_authors`, `dbo.ol_work_authors`, `dbo.ol_ratings`, `dbo.ol_reading_log`, `dbo.pg_books`, `dbo.pg_book_authors` and `dbo.work_book_links` of the default lakehouse, `lh_silver`. They are only read. The dates of the snapshots come from `staging.ol_ratings_raw` and from the folders of the Gutenberg catalogue in `lh_bronze`. The period of the subset comes from `vl_literary`.
# - **Output:** tables `quality.check_results` (one row per check and run, D74) and `quality.row_counts` (one row per table and run, D76) of the same lakehouse.
# - **Parameter:** `accept_row_changes`, normally `False`. With `True` a large change in the number of rows is only a warning, and the new counts become the reference of the next runs: for a change made on purpose, such as a larger sample (D77).
# 
# How it works:
# 
# - the checks are the entries of one list, `CHECKS`, run by one loop (D72). The query of a check returns one number, the count of wrong rows: the check passes when it is 0;
# - the severity follows the cause (D73): what only an error of ours can produce is `blocking`, what the source can legitimately do is a `warning`;
# - a check whose query fails, for example because its table does not exist, has the status `error` and stops the run whatever its severity: nothing is known about those rows;
# - every check runs, even after a failure, and the results are saved before the notebook stops: the log always explains why;
# - the log is only appended to. A second run adds its own rows, with another `run_id`: every run is an event of its own.
# 
# Checks of step 8.2:
# 
# - keys: no null and no repeated key in the tables with a key. `ol_ratings` and `ol_reading_log` have none, so their identical rows are not an error (D3);
# - rows without a dimension: events whose work is not in `ol_works` (blocking) and pairs whose author is not in `ol_authors` (warning, D35);
# - rows that point to a record no longer in silver, added by the review of phase 8: pairs of `ol_work_authors` without their work, entries of `pg_book_authors` without their book, links of `work_book_links` without their work or book (blocking: our code writes them from the tables they point to).
# 
# Checks of step 8.3 (D75):
# 
# - ratings from 1 to 5, the four shelves of the source, works published in the period of the subset: blocking, because `nb_silver_openlibrary` already leaves out every other value;
# - authors who die before they are born or live more than `MAX_LIFESPAN` years, in both sources: warning;
# - pairs whose author is born in the year of publication of the work or later: warning. The rule of D70 looks only at the oldest author, and only when every birth year is known;
# - languages of Gutenberg written as codes of 2 or 3 lower case letters separated by `; `: warning. Only the format is checked, not that the code exists.
# 
# Checks of step 8.4 (D76, D77). The checks above look at one row at a time, and an empty table passes them all:
# 
# - no table is empty: blocking, also with `accept_row_changes`;
# - rows of every table compared with the last good run, the most recent one without a blocking failure: a change, up or down, over `WARNING_CHANGE` is a warning, over `BLOCKING_CHANGE` is blocking. The comparison is not with the last run, or a blocked load would pass at the second attempt, compared with itself. In `check_results`, `wrong_rows` is then the difference in rows. The first run has nothing to compare with, and passes;
# - age of the snapshot of each source, over the days of `MAX_AGE_DAYS`: always a warning, because old data are still right and stopping the load would not make them newer (D78). `wrong_rows` is then the number of days over the limit.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# PARAMETERS CELL ********************

accept_row_changes = False  # True only for a run after a change made on purpose (D77)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone

from pyspark.sql import types as T

QUALITY_SCHEMA = "quality"
RESULTS_TABLE = f"{QUALITY_SCHEMA}.check_results"  # history of every run, append only (D74)
COUNTS_TABLE = f"{QUALITY_SCHEMA}.row_counts"      # rows of every table at every run, append only (D76)
BLOCKING = "blocking"   # a failure stops the notebook, so gold is not loaded (D73)
WARNING = "warning"     # a failure is logged, and the run goes on

# Expected values (step 8.3, D75). The ratings and the shelves are written here again on purpose, not shared with
# nb_silver_openlibrary: a wrong change there is found only if the check does not follow it.
RATING_MIN, RATING_MAX = 1, 5
SHELVES = ["Want to Read", "Currently Reading", "Already Read", "Stopped Reading"]
MAX_LIFESPAN = 120      # years; the longest life in silver is 120 (Ramanuja), and 85 entries are over 100
LANGUAGE_FORMAT = "^[a-z]{2,3}(; [a-z]{2,3})*$"  # for example "en" or "en; la"

# Change in the rows of a table from the last good run, as a share of those rows (step 8.4, D77). First values, chosen
# before a second real snapshot: to be reviewed with the next Open Library dump.
WARNING_CHANGE = 0.10
BLOCKING_CHANGE = 0.50

# Oldest age accepted for a snapshot, in days (step 8.4, D78). Open Library publishes a dump every month; the catalogue
# of Gutenberg is declared weekly, but it has already stayed the same for more than a month (docs/dataset.md).
MAX_AGE_DAYS = {"openlibrary": 45, "gutenberg": 90}

RESULTS_SCHEMA = T.StructType([
    T.StructField("run_id", T.StringType(), False),         # the same for every check of a run
    T.StructField("checked_at", T.TimestampType(), False),  # start of the run, UTC
    T.StructField("check_name", T.StringType(), False),
    T.StructField("table_name", T.StringType(), False),
    T.StructField("severity", T.StringType(), False),       # blocking or warning
    T.StructField("status", T.StringType(), False),         # passed, failed or error
    T.StructField("wrong_rows", T.LongType(), True),        # null when the query of the check failed
    T.StructField("error", T.StringType(), True),           # message of the failed query
])

COUNTS_SCHEMA = T.StructType([
    T.StructField("run_id", T.StringType(), False),
    T.StructField("checked_at", T.TimestampType(), False),
    T.StructField("table_name", T.StringType(), False),
    T.StructField("row_count", T.LongType(), False),
])

logger = get_logger("nb_quality_silver")  # defined in nb_silver_common


@dataclass(frozen=True)
class Check:
    """A quality check: query returns one row with one number, the count of wrong rows."""
    name: str
    table: str
    severity: str
    query: str


def key_checks(table: str, keys: list) -> list:
    """The two checks on the key of a table: no null column, no key repeated. Both are blocking (D73)."""
    name = table.split(".")[-1]
    columns = ", ".join(keys)
    any_null = " OR ".join(f"{key} IS NULL" for key in keys)
    return [
        Check(f"{name}_key_not_null", table, BLOCKING, f"SELECT COUNT(*) FROM {table} WHERE {any_null}"),
        # The rows beyond the first of each key. GROUP BY puts the nulls in one group, as if they were equal: they
        # are left out, because the check above counts them. SUM of no rows is null, hence the COALESCE.
        Check(f"{name}_key_unique", table, BLOCKING,
              f"SELECT COALESCE(SUM(copies - 1), 0) FROM (SELECT COUNT(*) AS copies FROM {table} "
              f"WHERE NOT ({any_null}) GROUP BY {columns} HAVING COUNT(*) > 1)"),
    ]


def reference_check(table: str, key: str, parent: str, severity: str) -> Check:
    """Rows of table whose key is not in parent.

    LEFT ANTI JOIN keeps the rows of the left table without a match, also those with a null key. An inner join
    would lose them without a warning; NOT IN would return no row at all if the parent had a null key.
    """
    name, parent_name = table.split(".")[-1], parent.split(".")[-1]
    return Check(f"{name}_in_{parent_name}", table, severity,
                 f"SELECT COUNT(*) FROM {table} c LEFT ANTI JOIN {parent} p ON c.{key} = p.{key}")


def value_check(table: str, name: str, wrong: str, severity: str) -> Check:
    """Rows of table for which the SQL condition wrong is true.

    A comparison with null gives null, which WHERE treats as false, so a row with a null is not counted unless the
    condition says it: IS NULL is written where a null is wrong, and left out where it only means "unknown".
    """
    return Check(f"{table.split('.')[-1]}_{name}", table, severity, f"SELECT COUNT(*) FROM {table} WHERE {wrong}")


def not_empty_check(table: str) -> Check:
    """One wrong "row" when the table has no rows: the other checks would all pass on it."""
    return Check(f"{table.split('.')[-1]}_not_empty", table, BLOCKING,
                 f"SELECT CASE WHEN COUNT(*) = 0 THEN 1 ELSE 0 END FROM {table}")


def run_check(check: Check) -> dict:
    """Run a check and return its result, without stopping when it fails."""
    result = {"check_name": check.name, "table_name": check.table, "severity": check.severity,
              "wrong_rows": None, "error": None}
    try:
        result["wrong_rows"] = int(spark.sql(check.query).first()[0])
        result["status"] = "passed" if result["wrong_rows"] == 0 else "failed"
    except Exception as error:  # any failure of the query: the other checks still run, and the log keeps the reason
        result["status"] = "error"
        result["error"] = str(error)[:1000]
    return result


def stops_run(result: dict) -> bool:
    """True for a failed blocking check, and for a check that could not run."""
    return result["status"] == "error" or (result["status"] == "failed" and result["severity"] == BLOCKING)


def last_good_counts() -> dict:
    """Rows of every table in the last run without a blocking failure; empty when there is none.

    The condition in HAVING is the one of stops_run, in SQL. A run that saved its counts but not its results, because
    it stopped in between, is left out by the join.
    """
    if not (spark.catalog.tableExists(RESULTS_TABLE) and spark.catalog.tableExists(COUNTS_TABLE)):
        return {}
    last = spark.sql(f"""
        SELECT c.run_id, MAX(c.checked_at) AS checked_at
        FROM {COUNTS_TABLE} c
        JOIN (SELECT run_id FROM {RESULTS_TABLE} GROUP BY run_id
              HAVING MAX(CASE WHEN status = 'error' OR (status = 'failed' AND severity = '{BLOCKING}')
                              THEN 1 ELSE 0 END) = 0) good ON c.run_id = good.run_id
        GROUP BY c.run_id ORDER BY checked_at DESC LIMIT 1""").first()
    if last is None:
        return {}
    logger.info("Last good run: %s, %s", last["run_id"], last["checked_at"])
    rows = spark.table(COUNTS_TABLE).filter(F.col("run_id") == last["run_id"]).collect()
    return {row["table_name"]: row["row_count"] for row in rows}


def row_change(table: str, rows: int, previous: int, accept: bool) -> dict:
    """Result of the comparison of the rows of a table with those of the last good run (D77).

    previous is None when there is no good run with this table. It is never 0: a run with an empty table is not good.
    """
    result = {"check_name": f"{table.split('.')[-1]}_row_change", "table_name": table, "severity": WARNING,
              "status": "passed", "wrong_rows": 0, "error": None}
    if not previous:
        logger.info("%s: %s rows, nothing to compare with", table, rows)
        return result
    change = (rows - previous) / previous
    logger.info("%s: %s rows, %s in the last good run (%+.1f%%)", table, rows, previous, 100 * change)
    if abs(change) > WARNING_CHANGE:
        result["status"] = "failed"
        result["wrong_rows"] = abs(rows - previous)
        if abs(change) > BLOCKING_CHANGE and not accept:
            result["severity"] = BLOCKING
    return result


def openlibrary_snapshot() -> date:
    """Date of the Open Library snapshot in staging. nb_silver_openlibrary stops if the staging tables do not share one
    snapshot (D33), so the smallest table is enough. If staging was loaded again and nb_silver_openlibrary has not
    run yet, this is the date of the new snapshot, not of silver (D78)."""
    return spark.table(staging_table("ratings")).agg(F.min("snapshot")).first()[0]


def gutenberg_snapshot(relative_path: str) -> date:
    """Date of the most recent Gutenberg folder in bronze, the one that nb_silver_gutenberg reads. relative_path is
    the folder of the catalogue in lh_bronze, from vl_literary."""
    workspace_id = notebookutils.runtime.context["currentWorkspaceId"]
    bronze_id = notebookutils.lakehouse.get(BRONZE_LAKEHOUSE, workspace_id)["id"]
    folder = bronze_path(workspace_id, bronze_id, relative_path)
    return date.fromisoformat(latest_date_folder(folder, "nb_bronze_gutenberg"))


def freshness(source: str, table: str, read_snapshot, today: date) -> dict:
    """Result of the age of the snapshot of a source (D78). read_snapshot is the function that returns its date.

    It is the date of the data, not of the download (D20): a source that stops publishing is found too.
    """
    result = {"check_name": f"{source}_freshness", "table_name": table, "severity": WARNING,
              "status": "passed", "wrong_rows": 0, "error": None}
    try:
        snapshot = read_snapshot()
        age = (today - snapshot).days
    except Exception as error:  # as in run_check: the other results are still saved
        return {**result, "status": "error", "wrong_rows": None, "error": str(error)[:1000]}
    logger.info("%s: snapshot of %s, %s days old, limit %s", source, snapshot, age, MAX_AGE_DAYS[source])
    if age > MAX_AGE_DAYS[source]:
        result["status"] = "failed"
        result["wrong_rows"] = age - MAX_AGE_DAYS[source]
    return result


def log_result(result: dict, unit: str = "wrong rows") -> None:
    """One line per result, at the level of its consequence. unit is what wrong_rows counts in this check."""
    if result["status"] == "passed":
        logger.info("%s: passed", result["check_name"])
        return
    level = logging.ERROR if stops_run(result) else logging.WARNING
    logger.log(level, "%s: %s (%s), %s", result["check_name"], result["status"], result["severity"],
               result["error"] or f"{result['wrong_rows']} {unit}")


def append_rows(rows: list, schema: T.StructType, table: str) -> None:
    """Append a few rows to a Delta table, created at the first run; coalesce writes one small file per run."""
    spark.createDataFrame(rows, schema).coalesce(1).write.format("delta").mode("append").saveAsTable(table)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

variables = notebookutils.variableLibrary.getLibrary("vl_literary")
year_from, year_to = int(variables.subset_year_from), int(variables.subset_year_to)
shelves = ", ".join(f"'{shelf}'" for shelf in SHELVES)
impossible_life = f"death_year < birth_year OR death_year - birth_year > {MAX_LIFESPAN}"  # unknown years pass

# Every table read by gold or by the linking: their rows are counted and compared (step 8.4).
TABLES = ["dbo.ol_works", "dbo.ol_authors", "dbo.ol_work_authors", "dbo.ol_ratings", "dbo.ol_reading_log",
          "dbo.pg_books", "dbo.pg_book_authors", "dbo.work_book_links"]

# The list of the checks (D72): a new check is a new entry. The comparison of the rows is not here, because its
# severity depends on the size of the change: it is made by row_change, for every table of TABLES. The age of the
# snapshots is not a count of rows, and is checked by freshness.
CHECKS = [
    # No empty table (step 8.4, D77).
    *[not_empty_check(table) for table in TABLES],
    # Keys (step 8.2).
    *key_checks("dbo.ol_works", ["work_key"]),
    *key_checks("dbo.ol_authors", ["author_key"]),
    *key_checks("dbo.ol_work_authors", ["work_key", "author_key"]),
    *key_checks("dbo.pg_books", ["ebook_id"]),
    *key_checks("dbo.pg_book_authors", ["ebook_id", "author_position"]),
    *key_checks("dbo.work_book_links", ["work_key", "ebook_id"]),
    # Rows without a dimension (step 8.2, D73).
    reference_check("dbo.ol_ratings", "work_key", "dbo.ol_works", BLOCKING),
    reference_check("dbo.ol_reading_log", "work_key", "dbo.ol_works", BLOCKING),
    reference_check("dbo.ol_work_authors", "author_key", "dbo.ol_authors", WARNING),
    # Rows that point to a record no longer in silver (review of phase 8, D73): written by our own code from the
    # tables they point to, so only a run stopped halfway or a notebook not run again can leave them.
    reference_check("dbo.ol_work_authors", "work_key", "dbo.ol_works", BLOCKING),
    reference_check("dbo.pg_book_authors", "ebook_id", "dbo.pg_books", BLOCKING),
    reference_check("dbo.work_book_links", "work_key", "dbo.ol_works", BLOCKING),
    reference_check("dbo.work_book_links", "ebook_id", "dbo.pg_books", BLOCKING),
    # Plausible values (step 8.3, D75).
    value_check("dbo.ol_ratings", "rating_valid",
                f"rating IS NULL OR rating NOT BETWEEN {RATING_MIN} AND {RATING_MAX}", BLOCKING),
    value_check("dbo.ol_reading_log", "shelf_valid", f"shelf IS NULL OR shelf NOT IN ({shelves})", BLOCKING),
    value_check("dbo.ol_works", "year_in_subset",
                f"first_publish_year IS NULL OR first_publish_year NOT BETWEEN {year_from} AND {year_to}", BLOCKING),
    value_check("dbo.ol_authors", "life_possible", impossible_life, WARNING),
    value_check("dbo.pg_book_authors", "life_possible", impossible_life, WARNING),
    Check("ol_work_authors_born_before_work", "dbo.ol_work_authors", WARNING,
          "SELECT COUNT(*) FROM dbo.ol_work_authors wa JOIN dbo.ol_works w ON wa.work_key = w.work_key "
          "JOIN dbo.ol_authors a ON wa.author_key = a.author_key WHERE a.birth_year >= w.first_publish_year"),
    value_check("dbo.pg_books", "language_format",
                f"language IS NULL OR language NOT RLIKE '{LANGUAGE_FORMAT}'", WARNING),
]

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# A pipeline could pass the text "False", which Python takes for true.
if not isinstance(accept_row_changes, bool):
    raise TypeError(f"accept_row_changes must be a boolean, not {accept_row_changes!r}")

run_id = uuid.uuid4().hex
checked_at = datetime.now(timezone.utc)
run = {"run_id": run_id, "checked_at": checked_at}
logger.info("Run %s, accept_row_changes = %s", run_id, accept_row_changes)

results = []
for check in CHECKS:
    results.append(run_check(check))
    log_result(results[-1])

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {QUALITY_SCHEMA}")

# Change in the rows (step 8.4). A missing table is already in error in the checks above, and has no rows to count.
previous_counts = last_good_counts()
counts = {table: spark.table(table).count() for table in TABLES if spark.catalog.tableExists(table)}
for table, rows in counts.items():
    results.append(row_change(table, rows, previous_counts.get(table), accept_row_changes))
    log_result(results[-1], "rows of difference")

for source, table, read_snapshot in [("openlibrary", "dbo.ol_works", openlibrary_snapshot),
                                     ("gutenberg", "dbo.pg_books",
                                      lambda: gutenberg_snapshot(variables.bronze_gutenberg_path))]:
    results.append(freshness(source, table, read_snapshot, checked_at.date()))
    log_result(results[-1], "days over the limit")

# Everything is saved before the notebook stops, or the reason of the stop would be lost (D71).
append_rows([{**run, "table_name": table, "row_count": rows} for table, rows in counts.items()],
            COUNTS_SCHEMA, COUNTS_TABLE)
append_rows([{**run, **result} for result in results], RESULTS_SCHEMA, RESULTS_TABLE)

count = {status: sum(result["status"] == status for result in results) for status in ("passed", "failed", "error")}
logger.info("%s: %s rows added; %s passed, %s failed, %s in error", RESULTS_TABLE, len(results),
            count["passed"], count["failed"], count["error"])

stopping = [result["check_name"] for result in results if stops_run(result)]
if stopping:
    raise RuntimeError(f"Run {run_id}: gold must not be loaded, failed checks: {', '.join(stopping)}")
logger.info("No blocking failure: gold can be loaded")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
