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
# - **Input:** `dbo.ol_works`, `dbo.ol_authors`, `dbo.ol_work_authors`, `dbo.ol_ratings`, `dbo.ol_reading_log`, `dbo.pg_books`, `dbo.pg_book_authors` and `dbo.work_book_links` of the default lakehouse, `lh_silver`. They are only read. The period of the subset comes from `vl_literary`.
# - **Output:** table `quality.check_results` of the same lakehouse, one row per check and run (D74).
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
# - rows without a dimension: events whose work is not in `ol_works` (blocking) and pairs whose author is not in `ol_authors` (warning, D35).
# 
# Checks of step 8.3 (D75):
# 
# - ratings from 1 to 5, the four shelves of the source, works published in the period of the subset: blocking, because `nb_silver_openlibrary` already leaves out every other value;
# - authors who die before they are born or live more than `MAX_LIFESPAN` years, in both sources: warning;
# - pairs whose author is born in the year of publication of the work or later: warning. The rule of D70 looks only at the oldest author, and only when every birth year is known;
# - languages of Gutenberg written as codes of 2 or 3 lower case letters separated by `; `: warning. Only the format is checked, not that the code exists.
# 
# An empty table passes these checks, because it has no wrong rows.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from pyspark.sql import types as T

QUALITY_SCHEMA = "quality"
RESULTS_TABLE = f"{QUALITY_SCHEMA}.check_results"  # history of every run, append only (D74)
BLOCKING = "blocking"   # a failure stops the notebook, so gold is not loaded (D73)
WARNING = "warning"     # a failure is logged, and the run goes on

# Expected values (step 8.3, D75). The ratings and the shelves are written here again on purpose, not shared with
# nb_silver_openlibrary: a wrong change there is found only if the check does not follow it.
RATING_MIN, RATING_MAX = 1, 5
SHELVES = ["Want to Read", "Currently Reading", "Already Read", "Stopped Reading"]
MAX_LIFESPAN = 120      # years; the longest life in silver is 120 (Ramanuja), and 85 entries are over 100
LANGUAGE_FORMAT = "^[a-z]{2,3}(; [a-z]{2,3})*$"  # for example "en" or "en; la"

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

# The list of the checks (D72): a new check is a new entry.
CHECKS = [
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

run_id = uuid.uuid4().hex
checked_at = datetime.now(timezone.utc)
logger.info("Run %s: %s checks", run_id, len(CHECKS))

results = []
for check in CHECKS:
    result = run_check(check)
    results.append({"run_id": run_id, "checked_at": checked_at, **result})
    if result["status"] == "passed":
        logger.info("%s: passed", check.name)
    else:
        level = logging.ERROR if stops_run(result) else logging.WARNING
        logger.log(level, "%s: %s (%s), %s", check.name, result["status"], check.severity,
                   result["error"] or f"{result['wrong_rows']} wrong rows")

# The results are saved before the notebook stops, or the reason of the stop would be lost (D71).
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {QUALITY_SCHEMA}")
(spark.createDataFrame(results, RESULTS_SCHEMA).coalesce(1)  # a few rows: one small file per run
 .write.format("delta").mode("append").saveAsTable(RESULTS_TABLE))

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
