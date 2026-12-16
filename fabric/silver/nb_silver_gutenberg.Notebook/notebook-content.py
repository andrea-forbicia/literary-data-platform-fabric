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

# # nb_silver_gutenberg
# 
# Cleans the Project Gutenberg catalogue of the bronze layer into the silver layer (phase 5, step 5.1).
# 
# - **Input:** `pg_catalog.csv.gz` in the most recent date folder of `Files/gutenberg/` of `lh_bronze`, read through a OneLake path built at run time from the IDs of the workspace and of `lh_bronze` (D22).
# - **Output:** table `dbo.pg_books` of the default lakehouse, `lh_silver`: one row per ebook of type `Text`, with typed columns; table `dbo.pg_book_authors`: one row per contributor of a book, with its position in the `Authors` field. Both are loaded with a MERGE (step 5.3.1).
# 
# Reading rules (`docs/dataset.md`):
# 
# - explicit schema, all columns as text: types are applied in step 5.1.3, where the values that do not convert are counted;
# - the header of the file is compared with the expected columns before reading, so a change of layout stops the run instead of shifting the columns;
# - multi-line CSV: quoted titles contain line breaks, so the file has more physical lines than records;
# - a quote inside a quoted field is written twice (`""`), so the escape character is `"`, not the backslash used by Spark by default;
# - a malformed record stops the run (`FAILFAST`): the catalogue is small and well formed, so a parsing error means the format changed;
# - on the snapshot measured in `docs/dataset.md` (2026-11-08) the number of records must be 79,769, or the run stops (D23). On another snapshot the comparison does not apply and the log says so.
# 
# Typing rules (step 5.1.3):
# 
# - text values are trimmed, and an empty value becomes null;
# - only the records with `Type` = `Text` are kept; the discarded records are counted per type;
# - types are applied with `try_cast`, which returns null for a value that does not convert, whatever the ANSI mode of the session;
# - a value is not converted when it is not empty before the cast and null after it (D24): a missing or non-convertible `ebook_id` stops the run, a non-convertible `issued` becomes null and is counted in the log.
# 
# Author rules (step 5.1.4, `docs/data-model.md`):
# 
# - the `Authors` field is split on `"; "`, and each entry keeps its position, which is the key together with `ebook_id`;
# - every contributor is kept: the role in the final square brackets goes to `role`, null for an author; `pseud.` is written as `pseudonym` (D26);
# - the last part after a comma holds the life dates when it has a known form of dates; it is kept as text in `life_dates`, and the rest of the entry is the name, as the source writes it;
# - `birth_year` and `death_year` take every stated year: `?` is dropped, `BCE` makes the year negative, a period of activity or a century gives no year (D27);
# - a last part with digits that matches no known form of dates stays in the name, and is counted with a warning.
# 
# Load rules (steps 5.3.1 and 5.3.2, D38, D39, D41, D42): the MERGE is written with the Delta Python API, and a table that does not exist is created empty first, so the first load is a MERGE too:
# 
# - the catalogue has no revision, so a matched row is updated when at least one column differs, compared with the null-safe equality `<=>` (D41); a rerun on the same catalogue updates nothing;
# - a repeated `ebook_id` stops the run: without a revision there is no rule to choose one of the rows, and the key is blocking (D24);
# - `pg_books` is merged on `ebook_id` and `pg_book_authors` on (`ebook_id`, `author_position`): new rows are inserted, changed rows updated, and the rows that the catalogue no longer holds are deleted (D39, D42). An empty source stops the run instead of emptying the table.

# CELL ********************

import logging
import re

import notebookutils
from delta.tables import DeltaTable
from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql import types as T

BRONZE_LAKEHOUSE = "lh_bronze"  # same name in every workspace: the deployment creates it (D22)
CATALOG_FILE = "pg_catalog.csv.gz"
DATE_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")  # date folders of bronze (D16, D20)

# Records of the snapshot measured in docs/dataset.md: a different count on the same file means a wrong read (D23).
REFERENCE_SNAPSHOT = "2026-11-08"
REFERENCE_RECORDS = 79_769

KEPT_TYPE = "Text"                 # only texts enter the analysis (docs/dataset.md)
BOOKS_TABLE = "dbo.pg_books"       # in the default lakehouse, lh_silver (D22)
AUTHORS_TABLE = "dbo.pg_book_authors"

# Entries of the Authors field, for example "Graham, J. J. (James John), 1850-1920 [Translator]".
AUTHOR_SEPARATOR = "; "
ROLE_SUFFIX = r"\s*\[([^\]]+)\]$"                 # role in square brackets at the end of an entry
ROLE_SPELLINGS = {"pseud.": "pseudonym"}          # two spellings of one role in the source (D26)
LAST_PART = r",\s*([^,]*)$"                       # text after the last comma
YEAR = r"\d+\??(?: BCE)?"                         # 1842, 1914?, 385 BCE, 621? BCE
YEAR_RANGE = rf"^(?:{YEAR}-(?:{YEAR})?|-{YEAR})$"  # 1743-1826, 1585?-, -1204?
# Known forms of life dates (D27): a range, a single year, a period of activity, a century.
LIFE_DATES = rf"^(?:{YEAR}-(?:{YEAR})?|-{YEAR}|{YEAR}|active .+|.+ century.*)$"

# Columns of the catalogue, in the order of the file (docs/dataset.md).
EXPECTED_HEADER = ["Text#", "Type", "Issued", "Title", "Language", "Authors", "Subjects", "LoCC", "Bookshelves"]

# Same columns with names usable in Spark, all read as text.
CATALOG_SCHEMA = T.StructType([
    T.StructField("text_id", T.StringType()),
    T.StructField("type", T.StringType()),
    T.StructField("issued", T.StringType()),
    T.StructField("title", T.StringType()),
    T.StructField("language", T.StringType()),
    T.StructField("authors", T.StringType()),
    T.StructField("subjects", T.StringType()),
    T.StructField("locc", T.StringType()),
    T.StructField("bookshelves", T.StringType()),
])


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
    """OneLake path of a file of lh_bronze (D22).

    OneLake accepts a workspace and an item both as IDs or both as names, never mixed
    (error FriendlyNameSupportDisabled). IDs are used: names may contain spaces.
    """
    return f"abfss://{workspace_id}@onelake.dfs.fabric.microsoft.com/{lakehouse_id}/{relative_path}"


def latest_date_folder(folder: str) -> str:
    """Name of the most recent date folder: ISO dates sort as text."""
    dates = sorted(item.name.rstrip("/") for item in notebookutils.fs.ls(folder)
                   if item.isDir and DATE_FOLDER.fullmatch(item.name.rstrip("/")))
    if not dates:
        raise FileNotFoundError(f"No date folder in {folder}: run nb_bronze_gutenberg first")
    return dates[-1]


def clean_text(column: str):
    """Trimmed value, or null when it is empty: empty fields may be read as null or as ""."""
    trimmed = F.trim(F.col(column))
    return F.when(trimmed != "", trimmed)


def changed_condition(columns: list) -> str:
    """MERGE condition true when at least one of the columns differs between source and target (D41).

    <=> is the null-safe equality: NULL <=> NULL is true, while NULL = NULL is null, which would mark every row
    with a null column as changed and rewrite it at every run.
    """
    return "NOT (" + " AND ".join(f"s.{column} <=> t.{column}" for column in columns) + ")"


def merge_table(source: DataFrame, table: str, keys: list, logger: logging.Logger) -> None:
    """MERGE of source into a Delta table on its key, with the Delta Python API (D38).

    The table is created empty when it does not exist, so the first load is a MERGE where every row is an insert.
    A matched row is updated only when a column other than the key differs (D41).
    The rows of the table that the source no longer holds are deleted (D39, D42).
    A MERGE that deletes would empty the table with an empty source, so an empty source stops the run (D42).
    A null key never matches, so its row would be inserted again at every run: the source must have none.
    A source column missing from the table makes the MERGE fail: the schema is not changed silently.
    """
    if source.isEmpty():
        raise ValueError(f"{table}: empty source, the MERGE would delete every row (D42)")
    DeltaTable.createIfNotExists(spark).tableName(table).addColumns(source.schema).execute()
    before = DeltaTable.forName(spark, table).history(1).first()["version"]

    condition = " AND ".join(f"t.{key} = s.{key}" for key in keys)
    merge = (DeltaTable.forName(spark, table).alias("t").merge(source.alias("s"), condition)
             .whenMatchedUpdateAll(condition=changed_condition([c for c in source.columns if c not in keys]))
             .whenNotMatchedInsertAll()
             .whenNotMatchedBySourceDelete())
    merge.execute()

    last = DeltaTable.forName(spark, table).history(1).first()
    rows = spark.table(table).count()
    if last["version"] == before:
        logger.info("%s: the MERGE wrote no new version, %s rows in the table", table, rows)
        return
    metrics = last["operationMetrics"]
    logger.info("%s: %s version %s, %s source rows, %s inserted, %s updated, %s deleted; %s rows in the table",
                table, last["operation"], last["version"], metrics.get("numSourceRows"),
                metrics.get("numTargetRowsInserted"), metrics.get("numTargetRowsUpdated"),
                metrics.get("numTargetRowsDeleted"), rows)


def year(dates, pattern: str, bce_pattern: str):
    """Year captured by pattern in a range of life dates, negative when bce_pattern matches (D27).

    The captured text has digits only, so the cast cannot fail; an empty capture gives null.
    """
    digits = F.regexp_extract(dates, pattern, 1)
    number = F.when(digits != "", digits.cast("int"))
    return F.when(dates.rlike(YEAR_RANGE), F.when(dates.rlike(bce_pattern), -number).otherwise(number))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

logger = get_logger("nb_silver_gutenberg")

context = notebookutils.runtime.context
variables = notebookutils.variableLibrary.getLibrary("vl_literary")
logger.info("Workspace %s (%s), default lakehouse %s, vl_literary.environment = %s",
            context["currentWorkspaceName"], context["currentWorkspaceId"],
            context["defaultLakehouseName"], variables.environment)

workspace_id = context["currentWorkspaceId"]
bronze_id = notebookutils.lakehouse.get(BRONZE_LAKEHOUSE, workspace_id)["id"]  # looked up by name in this workspace
logger.info("%s has ID %s", BRONZE_LAKEHOUSE, bronze_id)

source_folder = bronze_path(workspace_id, bronze_id, variables.bronze_gutenberg_path)  # .../Files/gutenberg
snapshot = latest_date_folder(source_folder)
catalog_path = f"{source_folder}/{snapshot}/{CATALOG_FILE}"
logger.info("Reading %s", catalog_path)

# Without inferSchema, Spark reads only the first line to name the columns: a cheap check of the layout.
header = spark.read.option("header", True).csv(catalog_path).columns
if header != EXPECTED_HEADER:
    raise ValueError(f"Unexpected header in {catalog_path}: {header}")

catalog = (
    spark.read
    .schema(CATALOG_SCHEMA)
    .option("header", True)       # skip the header line: names come from CATALOG_SCHEMA
    .option("multiLine", True)    # quoted fields contain line breaks
    .option("quote", '"')
    .option("escape", '"')        # "" inside a quoted field is one quote
    .option("mode", "FAILFAST")   # a malformed record stops the run
    .csv(catalog_path)
    .cache()                      # read again by every count below: the .gz is decompressed once
)

# Counts of step 5.1.1, compared with docs/dataset.md (79,769 records, 10,943 titles with a line break).
counts = catalog.agg(
    F.count(F.lit(1)).alias("records"),
    F.countDistinct("text_id").alias("distinct_ids"),
    F.sum(F.when(F.col("title").contains("\n"), 1).otherwise(0)).alias("titles_with_line_break"),
    # Empty fields may be read as null or as "", depending on quoting: count both.
    F.sum(F.when(F.coalesce(F.trim("authors"), F.lit("")) == "", 1).otherwise(0)).alias("empty_authors"),
).first()
logger.info("Snapshot %s: %s records, %s distinct ebook IDs, %s titles with a line break, %s without authors",
            snapshot, counts["records"], counts["distinct_ids"],
            counts["titles_with_line_break"], counts["empty_authors"])

# Step 5.1.2: on the reference snapshot the count is known, so a difference stops the run (D23).
if snapshot != REFERENCE_SNAPSHOT:
    logger.info("Snapshot %s is not the reference snapshot %s: record count not compared",
                snapshot, REFERENCE_SNAPSHOT)
elif counts["records"] != REFERENCE_RECORDS:
    raise ValueError(f"Snapshot {snapshot}: {counts['records']} records read, {REFERENCE_RECORDS} expected "
                     "(docs/dataset.md): check the reading options")
else:
    logger.info("Snapshot %s: record count matches docs/dataset.md (%s)", snapshot, REFERENCE_RECORDS)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.1.3: keep the texts and type the columns.
# try_cast returns null for a value that does not convert; a plain cast would raise an error with ANSI mode on.
logger.info("spark.sql.ansi.enabled = %s", spark.conf.get("spark.sql.ansi.enabled"))

cleaned = catalog.select(*[clean_text(column).alias(column) for column in catalog.columns])

# Records per type: everything that is not KEPT_TYPE is discarded.
for row in cleaned.groupBy("type").count().orderBy(F.desc("count")).collect():
    logger.info("Type %s: %s records%s", row["type"], row["count"], "" if row["type"] == KEPT_TYPE else " (discarded)")

typed = (
    cleaned
    .filter(F.col("type") == KEPT_TYPE)
    .select(
        F.col("text_id"),                                        # text value, kept for the counts below
        F.col("issued").alias("issued_text"),
        F.expr("try_cast(text_id AS INT)").alias("ebook_id"),
        F.col("title"),
        F.col("language"),
        F.expr("try_cast(issued AS DATE)").alias("issued"),     # ISO dates, for example 2004-01-01
        F.col("authors"),                                        # split into pg_book_authors below
    )
)

# A value is not converted when it is not empty before the cast and null after it (D24).
typing = typed.agg(
    F.count(F.lit(1)).alias("kept"),
    F.sum(F.when(F.col("text_id").isNull(), 1).otherwise(0)).alias("missing_ids"),
    F.sum(F.when(F.col("text_id").isNotNull() & F.col("ebook_id").isNull(), 1).otherwise(0)).alias("bad_ids"),
    F.sum(F.when(F.col("issued_text").isNull(), 1).otherwise(0)).alias("missing_issued"),
    F.sum(F.when(F.col("issued_text").isNotNull() & F.col("issued").isNull(), 1).otherwise(0)).alias("bad_issued"),
).first()
logger.info("%s records kept, %s discarded: %s without ebook ID, %s ebook IDs not converted, "
            "%s without issued date, %s issued dates not converted",
            typing["kept"], counts["records"] - typing["kept"], typing["missing_ids"], typing["bad_ids"],
            typing["missing_issued"], typing["bad_issued"])

# The key links a book to its authors and to Open Library: a row without it stops the run (D24).
if typing["missing_ids"] or typing["bad_ids"]:
    examples = [row["text_id"] for row in typed.filter(F.col("ebook_id").isNull()).limit(5).collect()]
    raise ValueError(f"{typing['missing_ids']} records without ebook ID and {typing['bad_ids']} not converted, "
                     f"for example {examples}")
if typing["bad_issued"]:
    examples = [row["issued_text"] for row in
                typed.filter(F.col("issued_text").isNotNull() & F.col("issued").isNull()).limit(5).collect()]
    logger.warning("%s issued dates not converted and written as null, for example %s", typing["bad_issued"], examples)

books = typed.select("ebook_id", "title", "language", "issued")

# Step 5.3.1: two rows with one ebook_id would make the MERGE fail, and without a revision there is no rule to
# choose one of them: the key is blocking, as in D24.
repeated = books.groupBy("ebook_id").count().filter(F.col("count") > 1)
if not repeated.isEmpty():
    examples = [row["ebook_id"] for row in repeated.limit(5).collect()]
    raise ValueError(f"{repeated.count()} ebook IDs repeated in the catalogue, for example {examples}")

# MERGE on ebook_id: new books inserted, changed books updated (D41), books no longer in the catalogue deleted (D42).
merge_table(books, BOOKS_TABLE, ["ebook_id"], logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 5.1.4: one row per contributor of a book, with name, role and life dates (D26, D27).
# posexplode keeps the position of each entry: Gutenberg has no author ID, so the position is part of the key.
entries = (
    typed
    .filter(F.col("authors").isNotNull())
    .select("ebook_id", F.posexplode(F.split("authors", AUTHOR_SEPARATOR)).alias("position", "entry"))
    .withColumn("entry", F.trim("entry"))
    .withColumn("role_text", F.regexp_extract("entry", ROLE_SUFFIX, 1))
    .withColumn("without_role", F.trim(F.regexp_replace("entry", ROLE_SUFFIX, "")))
    .withColumn("last_part", F.trim(F.regexp_extract("without_role", LAST_PART, 1)))
    .withColumn("has_dates", F.col("last_part").rlike(LIFE_DATES))
)

role = F.when(F.col("role_text") != "", F.col("role_text"))
for spelling, standard in ROLE_SPELLINGS.items():
    role = F.when(F.col("role_text") == spelling, standard).otherwise(role)

life_dates = F.when(F.col("has_dates"), F.col("last_part"))
book_authors = (
    entries
    .select(
        "ebook_id",
        (F.col("position") + 1).alias("author_position"),       # 1 for the first entry of the field
        F.when(F.col("has_dates"), F.trim(F.regexp_replace("without_role", LAST_PART, "")))
         .otherwise(F.col("without_role")).alias("name"),
        role.alias("role"),
        life_dates.alias("life_dates"),
        year(life_dates, r"^(\d+)", r"^\d+\?? BCE-").alias("birth_year"),
        year(life_dates, r"-(\d+)\??(?: BCE)?$", r"-\d+\?? BCE$").alias("death_year"),
        # Digits after the last comma that are not life dates: kept in the name, counted below.
        (~F.col("has_dates") & F.col("last_part").rlike(r"\d")).alias("unknown_dates"),
    )
)

authoring = book_authors.agg(
    F.count(F.lit(1)).alias("entries"),
    F.countDistinct("ebook_id").alias("books"),
    F.sum(F.when(F.col("role").isNotNull(), 1).otherwise(0)).alias("with_role"),
    F.sum(F.when(F.col("life_dates").isNotNull(), 1).otherwise(0)).alias("with_dates"),
    F.sum(F.when(F.col("birth_year").isNotNull(), 1).otherwise(0)).alias("with_birth"),
    F.sum(F.when(F.col("death_year").isNotNull(), 1).otherwise(0)).alias("with_death"),
    F.sum(F.when(F.col("birth_year") < 0, 1).otherwise(0)).alias("bce_births"),
    F.sum(F.when(F.coalesce(F.col("name"), F.lit("")) == "", 1).otherwise(0)).alias("empty_names"),
    F.sum(F.when(F.col("unknown_dates"), 1).otherwise(0)).alias("unknown_dates"),
).first()
logger.info("%s author entries in %s books: %s with a role, %s with life dates, %s with a birth year "
            "(%s before the common era), %s with a death year, %s with an empty name",
            authoring["entries"], authoring["books"], authoring["with_role"], authoring["with_dates"],
            authoring["with_birth"], authoring["bce_births"], authoring["with_death"], authoring["empty_names"])

if authoring["unknown_dates"]:
    examples = [row["name"] for row in book_authors.filter("unknown_dates").limit(5).collect()]
    logger.warning("%s entries end with digits that match no known form of life dates and stay in the name, "
                   "for example %s", authoring["unknown_dates"], examples)

# MERGE of every entry on (ebook_id, author_position): entries the catalogue no longer holds are deleted (D39).
merge_table(book_authors.drop("unknown_dates"), AUTHORS_TABLE, ["ebook_id", "author_position"], logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
