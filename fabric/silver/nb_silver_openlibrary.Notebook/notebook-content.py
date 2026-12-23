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

# # nb_silver_openlibrary
# 
# Cleans the Open Library dumps copied to `staging` by `nb_staging_openlibrary` into the silver layer (phase 5, steps 5.2.2 onwards, D33).
# 
# - **Input:** the tables `staging.ol_<dump>_raw` of the default lakehouse, `lh_silver` (D28), all from the same snapshot.
# - **Output:** table `staging.ol_rejected`: the records of works and authors that cannot be read, with the reason, rewritten at every run (D32). Tables `dbo.ol_works`, `dbo.ol_authors` and `dbo.ol_work_authors`, loaded with a MERGE (step 5.3.1), and `dbo.ol_ratings` and `dbo.ol_reading_log`, rewritten at every run (D3).
# 
# Sample rules (D29, D31):
# 
# - a work is in the sample when `xxhash64` of its key, modulo 100, is lower than `openlibrary_sample_percent` of `vl_literary`. The hash of a key never changes, so the same works are in the sample at every run and in every snapshot; 100 takes every work;
# - authors are not sampled on their own: the sample keeps the authors named by the readable works of the sample.
# 
# Reading rules (step 5.2.2):
# 
# - only the records of the expected type are read (`/type/work`, `/type/author`); the other types are counted in the log;
# - the JSON is read with `from_json` and an explicit schema of the fields used by silver, in `PERMISSIVE` mode: a line that does not fit the schema goes to the field `_corrupt_record` instead of stopping the run;
# - a record is unreadable, and goes to `staging.ol_rejected`, when its JSON is missing, is not valid JSON, does not fit the schema, has no key, or has a key different from the key column of the dump. The first reason that applies is recorded (D32);
# - `revision` and `last_modified` come from the columns of the dump and are typed with `try_cast`; the values that do not convert are counted;
# - works and authors stay in memory (cached) for the next steps of 5.2.
# 
# Year rules (step 5.2.3, D34): `first_publish_date`, `birth_date` and `death_date` are free text; each gets a year column (`first_publish_year`, `birth_year`, `death_year`) and keeps its text, like the life dates of Gutenberg (D27):
# 
# - the year is the first standalone number of 3 or 4 digits: a day or a month has at most 2 (`29 Jun 1929` gives 1929, `1880 or 81` gives 1880, `19` gives no year);
# - uncertain years are kept (`1577?`, `ca. 870`); `BC`, `B.C.` or `BCE` make the year negative, as in D27;
# - a period of activity or a century gives no year (`fl. 1549`, `active 18th century`, `18th cent.`); a day written as an ordinal keeps the year of its date (`9th April 1893` gives 1893), and a century written as an ordinal alone (`8th B.C.`) has at most 2 digits, so it gives no year anyway (D47);
# - a year after the year of the snapshot gives no year;
# - the values without a year are counted per reason in the log, with the most frequent texts as examples.
# 
# Bridge rules (step 5.2.4, D35): the array of author keys of each work becomes one row per pair (`work_key`, `author_key`):
# 
# - an author entry without a key (for example `{"type": {"key": "/type/author_role"}}`) has nothing to link: it is dropped and counted;
# - an author named twice by the same work gives one row: the pair is the key of the bridge;
# - a key not found among the authors is kept and counted: gold links it to the "Unknown" author (step 7.4);
# - the bridge stays in memory (cached) for the next steps of 5.2.
# 
# Event rules (step 5.2.5, D36): ratings and reading log are sampled with the same hash of the work key as the works (D31), so an event of a sampled work is kept even when the work is missing:
# 
# - `rating` becomes an integer and the date a `date`, with `try_cast`; `edition_key` is not kept (`docs/data-model.md`);
# - a row is discarded, and counted with a warning, when its work key is missing, its rating is not between 1 and 5 or its shelf is not one of the four of the source, or its date does not convert or is after the snapshot;
# - identical rows are kept: without a user they can be different readers (D3);
# - an event whose work is not among the readable works of the sample is kept and counted: gold links it to the "Unknown" work (step 7.4);
# - ratings and reading log stay in memory (cached) for the next steps of 5.2.
# 
# Subset rules (step 5.2.6, D2, D37, D102): fiction first published from `subset_year_from` to `subset_year_to` of `vl_literary`:
# 
# - a subject is a fiction subject when it contains `fiction`, `novel`, `novels`, `stories` or `tales` as a whole word, and not `nonfiction`, `non-fiction`, `non fiction` or `novelist(s)`: `regimental histories` and `cucurbitales` do not match;
# - a work is in the subset when its year is in the period, it has at least one fiction subject, and it is not criticism about fiction;
# - a work is criticism when one of its subjects contains `history and criticism` or `criticism and interpretation` (Open Library splits the subdivision into a subject of its own) and none of its other subjects starts with `fiction` or `juvenile fiction`. A subject such as `Fiction` is the genre of a novel, also when an annotated edition added a criticism subject to the work; an essay has the topic it is about, such as `English fiction` (D102);
# - a work whose year is not after the birth of any of its authors has a wrong year, so nothing says that it belongs to the period: it is left out (D70). The rule needs the birth year of every author of the work: with one unknown, or an author entry without a key, the year could be right;
# - every work outside the subset is counted with the first reason that excludes it: `no_year`, `outside_period`, `no_subjects`, `no_fiction_subject`, `criticism`, `before_author_birth`;
# - authors, bridge pairs and events follow the works: only the authors named by the works of the subset, the pairs and the events of those works. The events of works missing from the works dump are dropped too, and counted (D37 amends D36);
# - the subsets stay in memory (cached) for the incremental load of step 5.3.
# 
# Load rules (steps 5.3.1 and 5.3.2, D3, D38 to D40, D42, D46, D49); `merge_table`, `latest_revision` and `revision_condition` come from `nb_silver_common` (D45):
# 
# - works and authors keep one row per key, the highest revision, then the latest `last_modified`, as soon as they are read, so the bridge and the subset use the same revision as the MERGE (D49); the MERGE on the key inserts the new keys and updates a matched row only when the source revision is higher, when one of the two revisions is null (D40), or when the revisions are equal and a column differs with `<=>`, as after a change of a rule of silver (D46); a lower revision is never applied;
# - every MERGE deletes the rows that the source no longer holds, whether the source removed them or they left the subset or the sample (D39, D42): silver mirrors the latest snapshot, and the history stays in the Delta log. An empty source stops the run instead of emptying the table;
# - the bridge is merged whole on the pair (D39);
# - ratings and reading log have no key: they are rewritten from every dump, without `overwriteSchema` (D3); an empty subset of events stops the run instead of emptying the table, as for the MERGE (D42);
# - the columns are those of `docs/data-model.md`: the subjects and author keys of the works and the snapshot are not written.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import logging

import notebookutils
from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F
from pyspark.sql import types as T

REJECTED_TABLE = f"{STAGING_SCHEMA}.ol_rejected"  # unreadable records (D32)

# Silver tables in the default lakehouse, lh_silver, with the columns of docs/data-model.md (step 5.3.1).
WORKS_TABLE = "dbo.ol_works"
AUTHORS_TABLE = "dbo.ol_authors"
WORK_AUTHORS_TABLE = "dbo.ol_work_authors"
RATINGS_TABLE = "dbo.ol_ratings"
READING_LOG_TABLE = "dbo.ol_reading_log"
WORK_COLUMNS = ["work_key", "title", "first_publish_date", "first_publish_year", "revision", "last_modified"]
AUTHOR_COLUMNS = ["author_key", "name", "birth_date", "death_date", "birth_year", "death_year",
                  "revision", "last_modified"]
RATING_COLUMNS = ["work_key", "rating", "rating_date"]
READING_LOG_COLUMNS = ["work_key", "shelf", "log_date"]

SAMPLE_BUCKETS = 100  # openlibrary_sample_percent is a number of these buckets (D31)
CORRUPT_RECORD = "_corrupt_record"  # field filled by from_json with a line that does not fit the schema

WORK_TYPE = "/type/work"
AUTHOR_TYPE = "/type/author"

# Fields of the JSON used by silver (docs/data-model.md); every other field is ignored.
WORK_SCHEMA = T.StructType([
    T.StructField("key", T.StringType()),
    T.StructField("title", T.StringType()),
    T.StructField("first_publish_date", T.StringType()),       # free text, a year with year_from_text (D34)
    T.StructField("subjects", T.ArrayType(T.StringType())),     # used by the subset filter of step 5.2.6
    T.StructField("authors", T.ArrayType(T.StructType([         # [{"author": {"key": "/authors/OL...A"}, ...}]
        T.StructField("author", T.StructType([T.StructField("key", T.StringType())])),
    ]))),
    T.StructField(CORRUPT_RECORD, T.StringType()),
])

AUTHOR_SCHEMA = T.StructType([
    T.StructField("key", T.StringType()),
    T.StructField("name", T.StringType()),
    T.StructField("birth_date", T.StringType()),                # free text, a year with year_from_text (D34)
    T.StructField("death_date", T.StringType()),
    T.StructField(CORRUPT_RECORD, T.StringType()),
])

JSON_OPTIONS = {"mode": "PERMISSIVE", "columnNameOfCorruptRecord": CORRUPT_RECORD}

# Free-text dates (D34). A day or a month has at most 2 digits, so the first standalone number of 3 or 4 digits is
# the year. Java regular expressions, as used by regexp_extract and rlike; (?i) ignores the case.
YEAR_NUMBER = r"\b(\d{3,4})\b"
# Activity or century (D27). No rule on ordinals: 4th is often a day (9th April 1893), and a century of 1 or 2 digits
# (8th B.C.) never gives a year of 3 or 4 digits anyway (D47).
NOT_A_YEAR = r"(?i)\bfl\.|\bfloruit\b|\bactive\b|\bcent"
BEFORE_COMMON_ERA = r"(?i)\bb\.? ?c\.?(?:e\.?)?(?![a-z])"                        # BC, B.C., BCE, B.C.E.

# Subset filter (step 5.2.6, D37). (?i) ignores the case; \b is a word boundary, so "tales" does not match "cucurbitales".
FICTION_SUBJECT = r"(?i)\b(?:fiction|novels?|stories|tales)\b"
NOT_FICTION_SUBJECT = r"(?i)\bnon[- ]?fiction\b|\bnovelists?\b"
CRITICISM_SUBJECT = r"(?i)\bhistory and criticism\b|\bcriticism and interpretation\b"
# A subject that starts with the genre keeps a work with a criticism subject: "Fiction, general", not "English fiction" (D102).
GENRE_SUBJECT = r"(?i)^(?:juvenile )?fiction\b"

# Valid values of the events (docs/dataset.md, step 5.2.5).
RATING_MIN, RATING_MAX = 1, 5
SHELVES = ["Want to Read", "Currently Reading", "Already Read", "Stopped Reading"]

# Columns of staging.ol_rejected: the fields of the dump as text, the reason and the snapshot (D32).
REJECTED_COLUMNS = ["dump", "type", "key", "revision", "last_modified", "json", "reason", "snapshot"]


def in_sample(df: DataFrame, sample_percent: int, key_column: str = "work_key") -> DataFrame:
    """Rows whose work key falls in the sample: xxhash64 of the key, modulo 100, under the percentage (D31).

    The same key gives the same bucket in every dump, so works, ratings and reading log share the sample.
    pmod keeps the bucket between 0 and 99: xxhash64 can be negative.
    """
    return df.filter(F.pmod(F.xxhash64(key_column), F.lit(SAMPLE_BUCKETS)) < sample_percent)


def staging_snapshot(table: str) -> str:
    """Snapshot of a staging table: every row must carry the same date (D33)."""
    if "snapshot" not in spark.table(table).columns:
        raise ValueError(f"{table} has no snapshot column: run nb_staging_openlibrary first")
    row = spark.table(table).agg(F.min("snapshot").alias("first"), F.max("snapshot").alias("last"),
                                 F.count(F.lit(1)).alias("rows")).first()
    if row["first"] is None or row["first"] != row["last"]:
        raise ValueError(f"{table}: snapshots from {row['first']} to {row['last']} in {row['rows']} rows, one expected")
    return row["first"].isoformat()


def keep_type(raw: DataFrame, expected_type: str, dump: str, logger: logging.Logger) -> DataFrame:
    """Records of the expected type; the other types are counted in the log, not rejected."""
    for row in raw.groupBy("type").count().orderBy(F.desc("count")).collect():
        logger.info("%s, type %s: %s records%s", dump, row["type"], row["count"],
                    "" if row["type"] == expected_type else " (not read)")
    return raw.filter(F.col("type") == expected_type)


def parse_json(raw: DataFrame, schema: T.StructType) -> DataFrame:
    """Rows of a dump with the JSON parsed into the column doc and the reason it cannot be read, if any (D32).

    The result is cached: it is split below into readable and unreadable rows, and staging is read once.
    """
    doc = F.col("doc")
    reason = (
        F.when(F.col("json").isNull(), "missing_json")                      # line with fewer fields (step 5.2.1)
        # get_json_object returns null for text that is not valid JSON: it tells broken JSON from a schema mismatch.
        .when(doc[CORRUPT_RECORD].isNotNull() & F.get_json_object("json", "$").isNull(), "invalid_json")
        .when(doc[CORRUPT_RECORD].isNotNull(), "schema_mismatch")
        .when(doc["key"].isNull(), "missing_key")
        .when(doc["key"] != F.col("key"), "key_mismatch")
    )
    return (raw.withColumn("doc", F.from_json("json", schema, JSON_OPTIONS))
            .withColumn("reason", reason)
            .cache())


def log_reasons(parsed: DataFrame, dump: str, logger: logging.Logger) -> None:
    """Readable and unreadable records of a dump, per reason, with a few keys as examples."""
    for row in parsed.groupBy("reason").count().orderBy(F.desc("count")).collect():
        if row["reason"] is None:
            logger.info("%s: %s readable records", dump, row["count"])
        else:
            examples = [r["key"] for r in parsed.filter(F.col("reason") == row["reason"]).limit(5).collect()]
            logger.warning("%s: %s unreadable records, reason %s, for example %s",
                           dump, row["count"], row["reason"], examples)


def rejected_rows(parsed: DataFrame, dump: str) -> DataFrame:
    """Unreadable records in the layout of staging.ol_rejected."""
    return (parsed.filter(F.col("reason").isNotNull())
            .withColumn("dump", F.lit(dump))
            .select(*REJECTED_COLUMNS))


def typed_metadata() -> list:
    """revision and last_modified typed with try_cast, which returns null for a value that does not convert."""
    return [F.expr("try_cast(revision AS INT)").alias("revision"),
            F.expr("try_cast(last_modified AS TIMESTAMP)").alias("last_modified")]


def year_from_text(text: Column, max_year: int) -> Column:
    """Year stated in a free-text date, negative before the common era, null when there is none (D34).

    regexp_extract returns an empty string, not null, when the pattern does not match.
    """
    digits = F.regexp_extract(text, YEAR_NUMBER, 1)
    number = F.when(digits != "", digits.cast("int"))
    year = F.when(text.rlike(BEFORE_COMMON_ERA), -number).otherwise(number)
    return (F.when(text.rlike(NOT_A_YEAR), F.lit(None).cast("int"))
            .when(year <= max_year, year))


def log_years(df: DataFrame, text_column: str, year_column: str, dump: str, logger: logging.Logger) -> None:
    """Texts that became a year and texts that did not, per reason, with the most frequent texts as examples."""
    text = F.col(text_column)
    outcome = (F.when(F.col(year_column).isNotNull(), "year")
               .when(text.rlike(NOT_A_YEAR), "activity_or_century")
               .when(F.regexp_extract(text, YEAR_NUMBER, 1) != "", "after_snapshot")
               .otherwise("no_year"))
    outcomes = df.filter(text.isNotNull()).withColumn("outcome", outcome).cache()
    for row in outcomes.groupBy("outcome").count().orderBy(F.desc("count")).collect():
        if row["outcome"] == "year":
            logger.info("%s, %s: %s texts give %s", dump, text_column, row["count"], year_column)
        else:
            examples = [r[text_column] for r in outcomes.filter(F.col("outcome") == row["outcome"])
                        .groupBy(text_column).count().orderBy(F.desc("count")).limit(5).collect()]
            logger.warning("%s, %s: %s texts without a year, reason %s, for example %s",
                           dump, text_column, row["count"], row["outcome"], examples)
    year_range = df.agg(F.min(year_column).alias("first"), F.max(year_column).alias("last")).first()
    logger.info("%s, %s: from %s to %s", dump, year_column, year_range["first"], year_range["last"])
    outcomes.unpersist()


def clean_events(dump: str, value_column: str, value: Column, is_valid, date_column: str,
                 sample_percent: int, works: DataFrame, logger: logging.Logger) -> DataFrame:
    """Events of the sampled works, typed and checked; invalid rows are counted and discarded (D36).

    value types the source column, is_valid tells a valid typed value. Events whose work is missing are kept.
    The result is cached.
    """
    raw = spark.table(staging_table(dump))
    typed_value, typed_date = F.col("typed_value"), F.col("typed_date")
    reason = (
        F.when(F.col("work_key").isNull(), "missing_work_key")
        # isNull first: a comparison with null gives null, which when() treats as false
        .when(typed_value.isNull() | ~is_valid(typed_value), "invalid_value")
        .when(typed_date.isNull(), "invalid_date")
        .when(typed_date > F.col("snapshot"), "date_after_snapshot")
    )
    checked = (in_sample(raw, sample_percent)
               .withColumn("typed_value", value)
               .withColumn("typed_date", F.expr(f"try_cast({date_column} AS DATE)"))
               .withColumn("reason", reason)
               .cache())
    logger.info("%s: %s rows in staging, %s in the sample", dump, raw.count(), checked.count())
    for row in checked.filter(F.col("reason").isNotNull()).groupBy("reason").count().collect():
        examples = [(r["work_key"], r[value_column], r[date_column]) for r in
                    checked.filter(F.col("reason") == row["reason"]).limit(5).collect()]
        logger.warning("%s: %s rows discarded, reason %s, for example %s", dump, row["count"], row["reason"], examples)

    events = (checked.filter(F.col("reason").isNull())
              .select("work_key", typed_value.alias(value_column), typed_date.alias(date_column), "snapshot")
              .cache())
    orphans = events.join(works.select("work_key"), "work_key", "left_anti")
    counts = orphans.agg(F.count(F.lit(1)).alias("rows"), F.countDistinct("work_key").alias("keys")).first()
    logger.info("%s: %s events kept", dump, events.count())
    if counts["rows"]:
        logger.warning("%s: %s events of %s works not among the readable works of the sample, kept (D36)",
                       dump, counts["rows"], counts["keys"])
    checked.unpersist()
    return events


def count_not_converted(raw: DataFrame, table: str, logger: logging.Logger) -> None:
    """Values of revision and last_modified not empty before try_cast and null after it (D24)."""
    row = (raw.select("revision", "last_modified")
           .agg(*[F.sum(F.when(F.col(c).isNotNull() & F.expr(f"try_cast({c} AS {t})").isNull(), 1)
                        .otherwise(0)).alias(c)
                  for c, t in [("revision", "INT"), ("last_modified", "TIMESTAMP")]])
           .first())
    if row["revision"] or row["last_modified"]:
        logger.warning("%s: %s revisions and %s last_modified values not converted, written as null",
                       table, row["revision"], row["last_modified"])
    else:
        logger.info("%s: every revision and last_modified value converted", table)


def any_subject(subjects: Column, condition) -> Column:
    """True when at least one subject meets the condition, false for a work without subjects.

    exists returns null for a null array, or when a null subject leaves the answer open: coalesce makes it false.
    """
    return F.coalesce(F.exists(subjects, condition), F.lit(False))


def keep_in_subset(df: DataFrame, keys: DataFrame, key_column: str, name: str, logger: logging.Logger) -> DataFrame:
    """Rows whose key is among the keys of the subset, with a semi-join; kept and dropped rows are counted.

    The result is cached.
    """
    kept = df.join(keys, key_column, "left_semi").cache()
    total, kept_rows = df.count(), kept.count()
    logger.info("%s: %s of %s rows in the subset, %s dropped", name, kept_rows, total, total - kept_rows)
    return kept

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

logger = get_logger("nb_silver_openlibrary")

context = notebookutils.runtime.context
variables = notebookutils.variableLibrary.getLibrary("vl_literary")
logger.info("Workspace %s (%s), default lakehouse %s, vl_literary.environment = %s",
            context["currentWorkspaceName"], context["currentWorkspaceId"],
            context["defaultLakehouseName"], variables.environment)

dump_names = [name.strip() for name in variables.openlibrary_dump_names.split(",") if name.strip()]

# Every staging table must come from the same snapshot: a stale copy of one dump stops the run (D33).
snapshots = {name: staging_snapshot(staging_table(name)) for name in dump_names}
if len(set(snapshots.values())) != 1:
    raise ValueError(f"Staging tables from different snapshots {snapshots}: run nb_staging_openlibrary")
snapshot = next(iter(snapshots.values()))
logger.info("Staging snapshot %s for %s", snapshot, ", ".join(staging_table(name) for name in dump_names))
max_year = int(snapshot[:4])  # a year after the snapshot cannot be a publication, a birth or a death (D34)

sample_percent = int(variables.openlibrary_sample_percent)
if not 1 <= sample_percent <= SAMPLE_BUCKETS:
    raise ValueError(f"openlibrary_sample_percent = {sample_percent}: it must be between 1 and {SAMPLE_BUCKETS}")
logger.info("Sample: %s%% of the works (D31)", sample_percent)

year_from, year_to = int(variables.subset_year_from), int(variables.subset_year_to)
if year_from > year_to:
    raise ValueError(f"subset_year_from = {year_from} is after subset_year_to = {year_to}")
logger.info("Subset: fiction first published from %s to %s (D2)", year_from, year_to)
logger.info("spark.sql.ansi.enabled = %s", spark.conf.get("spark.sql.ansi.enabled"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.2, works: sample on the key column of the dump, then the JSON of the sample only (D31).
works_raw = spark.table(staging_table("works"))
works_sample = in_sample(works_raw, sample_percent, "key")
logger.info("works: %s records in staging", works_raw.count())

works_parsed = parse_json(keep_type(works_sample, WORK_TYPE, "works", logger), WORK_SCHEMA)
log_reasons(works_parsed, "works", logger)

works_readable = works_parsed.filter(F.col("reason").isNull())
# One row per key before every next step (D40, D49): the bridge, the subset and the MERGE all see the same revision.
works = latest_revision(
    works_readable
    .select(
        F.col("key").alias("work_key"),
        F.col("doc.title").alias("title"),
        F.col("doc.first_publish_date").alias("first_publish_date"),
        year_from_text(F.col("doc.first_publish_date"), max_year).alias("first_publish_year"),   # step 5.2.3
        F.col("doc.subjects").alias("subjects"),
        F.col("doc.authors.author.key").alias("author_keys"),   # array of the author keys, in source order
        *typed_metadata(),
        F.col("snapshot"),
    ),
    "work_key", "works", logger,  # the result is cached: used by every next step of 5.2
)
count_not_converted(works_readable, "works", logger)

presence = works.agg(
    F.count(F.lit(1)).alias("works"),
    F.sum(F.when(F.col("title").isNull(), 1).otherwise(0)).alias("without_title"),
    F.sum(F.when(F.col("first_publish_date").isNotNull(), 1).otherwise(0)).alias("with_date"),
    F.sum(F.when(F.size("subjects") > 0, 1).otherwise(0)).alias("with_subjects"),
    F.sum(F.when(F.size("author_keys") > 0, 1).otherwise(0)).alias("with_authors"),
    # An entry of authors in another form (for example without "author") gives a null key: counted, not guessed.
    F.sum(F.when(F.exists("author_keys", lambda key: key.isNull()), 1).otherwise(0)).alias("null_author_keys"),
).first()
logger.info("works: %s readable in the sample, %s without title, %s with first_publish_date, %s with subjects, "
            "%s with authors", presence["works"], presence["without_title"], presence["with_date"],
            presence["with_subjects"], presence["with_authors"])
if presence["null_author_keys"]:
    examples = [row["work_key"] for row in
                works.filter(F.exists("author_keys", lambda key: key.isNull())).limit(5).collect()]
    logger.warning("works: %s works have an author entry without a key, for example %s",
                   presence["null_author_keys"], examples)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.2, authors: only those named by the readable works of the sample, kept with a semi-join (D31).
author_keys = (works.select(F.explode("author_keys").alias("key"))
               .filter(F.col("key").isNotNull())
               .distinct())
authors_raw = spark.table(staging_table("authors"))
authors_sample = authors_raw.join(author_keys, "key", "left_semi")
logger.info("authors: %s records in staging, %s distinct keys named by the works of the sample",
            authors_raw.count(), author_keys.count())

authors_parsed = parse_json(keep_type(authors_sample, AUTHOR_TYPE, "authors", logger), AUTHOR_SCHEMA)
log_reasons(authors_parsed, "authors", logger)

authors_readable = authors_parsed.filter(F.col("reason").isNull())
authors = latest_revision(  # one row per key, as for the works (D40, D49)
    authors_readable
    .select(
        F.col("key").alias("author_key"),
        F.col("doc.name").alias("name"),
        F.col("doc.birth_date").alias("birth_date"),
        F.col("doc.death_date").alias("death_date"),
        year_from_text(F.col("doc.birth_date"), max_year).alias("birth_year"),                   # step 5.2.3
        year_from_text(F.col("doc.death_date"), max_year).alias("death_year"),
        *typed_metadata(),
        F.col("snapshot"),
    ),
    "author_key", "authors", logger,  # the result is cached: used by every next step of 5.2
)
count_not_converted(authors_readable, "authors", logger)

# Keys named by the works without a readable author record: the bridge of step 5.2.4 decides what to do with them.
missing = author_keys.join(authors.select(F.col("author_key").alias("key")), "key", "left_anti")
named = authors.agg(
    F.count(F.lit(1)).alias("authors"),
    F.countDistinct("author_key").alias("distinct_keys"),
    F.sum(F.when(F.col("name").isNull(), 1).otherwise(0)).alias("without_name"),
    F.sum(F.when(F.col("birth_date").isNotNull(), 1).otherwise(0)).alias("with_birth"),
    F.sum(F.when(F.col("death_date").isNotNull(), 1).otherwise(0)).alias("with_death"),
).first()
logger.info("authors: %s readable in the sample (%s distinct keys), %s without name, %s with birth_date, "
            "%s with death_date; %s keys named by the works have no readable author record, for example %s",
            named["authors"], named["distinct_keys"], named["without_name"], named["with_birth"],
            named["with_death"], missing.count(), [row["key"] for row in missing.limit(5).collect()])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.3: free-text dates to years, computed when works and authors are read (D34); here only counted.
log_years(works, "first_publish_date", "first_publish_year", "works", logger)
log_years(authors, "birth_date", "birth_year", "authors", logger)
log_years(authors, "death_date", "death_year", "authors", logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.4: bridge between works and authors, one row per pair (D35).
# explode gives one row per element of the array and no row for a work without authors.
entries = works.select("work_key", F.explode("author_keys").alias("author_key"))
work_authors = (
    entries
    .filter(F.col("author_key").isNotNull())            # entry without a key: nothing to link
    .dropDuplicates(["work_key", "author_key"])         # the pair is the key of the bridge
    .cache()  # used by the next steps of 5.2
)

entry_counts = entries.agg(
    F.count(F.lit(1)).alias("entries"),
    F.sum(F.when(F.col("author_key").isNull(), 1).otherwise(0)).alias("without_key"),
).first()
pairs = work_authors.count()
duplicates = entry_counts["entries"] - entry_counts["without_key"] - pairs

# Keys without a readable author record are kept: gold links them to the "Unknown" author (step 7.4).
orphans = work_authors.join(authors.select("author_key"), "author_key", "left_anti")
orphan_counts = orphans.agg(F.count(F.lit(1)).alias("pairs"),
                            F.countDistinct("author_key").alias("keys")).first()

logger.info("work_authors: %s author entries; %s without a key dropped, %s repeated pairs dropped; "
            "%s pairs of %s works in the bridge",
            entry_counts["entries"], entry_counts["without_key"], duplicates, pairs,
            work_authors.select("work_key").distinct().count())
if orphan_counts["pairs"]:
    logger.warning("work_authors: %s pairs with %s author keys not found among the authors, kept (D35), for example %s",
                   orphan_counts["pairs"], orphan_counts["keys"],
                   [row["author_key"] for row in orphans.select("author_key").distinct().limit(5).collect()])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.5: ratings and reading log of the sampled works, typed and checked (D36). Identical rows are kept (D3).
ratings = clean_events("ratings", "rating", F.expr("try_cast(rating AS INT)"),
                       lambda rating: rating.between(RATING_MIN, RATING_MAX), "rating_date",
                       sample_percent, works, logger)
reading_log = clean_events("reading-log", "shelf", F.col("shelf"),
                           lambda shelf: shelf.isin(SHELVES), "log_date",
                           sample_percent, works, logger)
for row in reading_log.groupBy("shelf").count().orderBy(F.desc("count")).collect():
    logger.info("reading-log, shelf %s: %s events", row["shelf"], row["count"])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.6: subset filter on the works (D2, D37, D102); authors, bridge pairs and events follow the works.
year = F.col("first_publish_year")
has_fiction = any_subject("subjects", lambda s: s.rlike(FICTION_SUBJECT) & ~s.rlike(NOT_FICTION_SUBJECT))
has_criticism = any_subject("subjects", lambda s: s.rlike(CRITICISM_SUBJECT))
# "Fiction, history and criticism" starts with the genre, but it is criticism: it does not count as a genre (D102).
has_genre = any_subject("subjects", lambda s: s.rlike(GENRE_SUBJECT) & ~s.rlike(CRITICISM_SUBJECT))

# Birth year of the oldest author of each work, null when the birth year of one of its authors is not known (D70).
# The entries without a key are not in work_authors: the rule below looks for them in author_keys.
oldest_author = (
    work_authors.join(authors.select("author_key", "birth_year"), "author_key", "left")
    .groupBy("work_key")
    .agg(F.when(F.count("birth_year") == F.count(F.lit(1)), F.min("birth_year")).alias("oldest_birth_year"))
)

# The first rule that excludes a work is its reason; null means the work is in the subset.
classified = (
    works
    .join(oldest_author, "work_key", "left")            # a work without authors stays, with a null birth year
    .withColumn("has_fiction", has_fiction)
    .withColumn("subset_reason",
                F.when(year.isNull(), "no_year")
                .when(~year.between(year_from, year_to), "outside_period")
                .when(F.coalesce(F.size("subjects"), F.lit(0)) <= 0, "no_subjects")  # size of a null array: -1 or null
                .when(~F.col("has_fiction"), "no_fiction_subject")
                .when(has_criticism & ~has_genre, "criticism")
                # Last, so its count is the works that only this rule leaves out. A null birth year never matches.
                # An author entry without a key is an author with an unknown birth year, so the rule does not apply.
                .when((year <= F.col("oldest_birth_year")) & ~F.exists("author_keys", lambda key: key.isNull()),
                      "before_author_birth"))
    .cache()
)
for row in classified.groupBy("subset_reason").count().orderBy(F.desc("count")).collect():
    if row["subset_reason"] is None:
        logger.info("works: %s in the subset", row["count"])
    else:
        logger.info("works: %s outside the subset, reason %s", row["count"], row["subset_reason"])

# Fiction lost to the year, the measure that D2 was reviewed on.
lost = classified.filter(F.col("has_fiction")).agg(
    F.count(F.lit(1)).alias("fiction"),
    F.sum(F.when(F.col("subset_reason") == "no_year", 1).otherwise(0)).alias("no_year"),
    F.sum(F.when(F.col("subset_reason") == "outside_period", 1).otherwise(0)).alias("outside_period"),
).first()
logger.info("works: %s with a fiction subject in any year; %s of them without a year, %s outside the period",
            lost["fiction"], lost["no_year"], lost["outside_period"])
criticism = [(row["work_key"], row["title"]) for row in
             classified.filter(F.col("subset_reason") == "criticism").limit(5).collect()]
if criticism:
    logger.info("works: excluded as criticism, for example %s", criticism)
# Works that the genre keeps in the subset although they have a criticism subject: an essay kept by mistake shows up here.
annotated = classified.filter(F.col("subset_reason").isNull() & has_criticism)
logger.info("works: %s in the subset with a criticism subject, kept for their genre (D102), for example %s",
            annotated.count(),
            [(row["work_key"], row["title"]) for row in annotated.orderBy("work_key").limit(10).collect()])
wrong_year = [(row["work_key"], row["title"], row["first_publish_year"], row["oldest_birth_year"]) for row in
              classified.filter(F.col("subset_reason") == "before_author_birth").orderBy("work_key").limit(10).collect()]
if wrong_year:
    logger.warning("works: excluded because published before the birth of their authors (key, title, year, birth), "
                   "for example %s", wrong_year)

subset_works = (classified.filter(F.col("subset_reason").isNull())
                .drop("has_fiction", "subset_reason", "oldest_birth_year").cache())
# The most frequent fiction subjects of the subset: a value caught by mistake shows up here at every run.
top_subjects = (subset_works.select(F.explode(F.array_distinct("subjects")).alias("subject"))
                .filter(F.col("subject").rlike(FICTION_SUBJECT) & ~F.col("subject").rlike(NOT_FICTION_SUBJECT))
                .groupBy("subject").count().orderBy(F.desc("count"), "subject").limit(15).collect())
logger.info("works: most frequent fiction subjects in the subset %s",
            [(row["subject"], row["count"]) for row in top_subjects])

subset_keys = subset_works.select("work_key")
subset_work_authors = keep_in_subset(work_authors, subset_keys, "work_key", "work_authors", logger)
subset_authors = keep_in_subset(authors, subset_work_authors.select("author_key").distinct(),
                                "author_key", "authors", logger)
subset_ratings = keep_in_subset(ratings, subset_keys, "work_key", "ratings", logger)
subset_reading_log = keep_in_subset(reading_log, subset_keys, "work_key", "reading-log", logger)
classified.unpersist()  # before the loop: as the last line of the cell, its DataFrame would be printed
for name, events in [("ratings", ratings), ("reading-log", reading_log)]:
    missing = events.join(works.select("work_key"), "work_key", "left_anti").count()
    logger.info("%s: %s events of works missing from the works dump dropped with the subset (D37)", name, missing)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.2.2: unreadable records of works and authors, set aside instead of lost (D32).
# Overwrite: the table holds the records rejected by the last run, so a rerun does not add duplicates.
rejected = rejected_rows(works_parsed, "works").unionByName(rejected_rows(authors_parsed, "authors"))
rejected.write.format("delta").mode("overwrite").saveAsTable(REJECTED_TABLE)

written = spark.table(REJECTED_TABLE)
logger.info("%s written: %s rows", REJECTED_TABLE, written.count())
for row in written.groupBy("dump", "reason").count().orderBy("dump", "reason").collect():
    logger.info("%s: %s %s records", REJECTED_TABLE, row["count"], f"{row['dump']}/{row['reason']}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Steps 5.3.1 and 5.3.2: incremental load of the dbo tables (D3, D38 to D40, D42, D46). The snapshot is logged, not written.
# Every MERGE deletes the rows that the subset no longer holds (D39, D42).
logger.info("Loading the dbo tables from snapshot %s", snapshot)

# Works and authors, already one row per key (D49): a MERGE that updates more recent revisions (D40), and rows with
# the same revision whose columns differ, as after a change of a rule of silver (D46).
merge_table(subset_works.select(*WORK_COLUMNS), WORKS_TABLE, ["work_key"], logger,
            update_condition=revision_condition([c for c in WORK_COLUMNS if c not in ("work_key", "revision")]))
merge_table(subset_authors.select(*AUTHOR_COLUMNS), AUTHORS_TABLE, ["author_key"], logger,
            update_condition=revision_condition([c for c in AUTHOR_COLUMNS if c not in ("author_key", "revision")]))

# Bridge: the pair is the whole row, so there is nothing to update (D39).
merge_table(subset_work_authors.select("work_key", "author_key"), WORK_AUTHORS_TABLE, ["work_key", "author_key"],
            logger)

# Events: no key, so a full overwrite from every dump (D3). No overwriteSchema: a change of columns or types
# makes the write fail instead of replacing the schema.
# An empty source stops the run instead of emptying the table, as for the MERGE (D42).
for events, columns, table in [(subset_ratings, RATING_COLUMNS, RATINGS_TABLE),
                               (subset_reading_log, READING_LOG_COLUMNS, READING_LOG_TABLE)]:
    if events.isEmpty():
        raise ValueError(f"{table}: no events in the subset, the overwrite would empty the table (D42)")
    events.select(*columns).write.format("delta").mode("overwrite").saveAsTable(table)
    logger.info("%s written: %s rows", table, spark.table(table).count())

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
