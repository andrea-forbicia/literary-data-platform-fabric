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
# Functions shared by the notebooks of the silver layer (D45). It is not run on its own: `nb_staging_openlibrary`, `nb_silver_gutenberg`, `nb_silver_openlibrary`, `nb_silver_linking`, `nb_quality_silver`, `nb_test_silver_merge` and `nb_test_linking` include it with `%run nb_silver_common`, so the functions are defined in the session of that notebook and use its default lakehouse, `lh_silver`.
# 
# - **Input:** none.
# - **Output:** none; it only defines functions and constants.
# 
# Load rules (steps 5.3.1 and 5.3.2, D38 to D42, D46):
# 
# - the MERGE is written with the Delta Python API, and a table that does not exist is created empty first, so the first load is a MERGE too (D38);
# - a matched row is updated only when the update condition holds: a higher revision, a null one, or the same revision with a column that differs, for Open Library (D40, D46); a column that differs with the null-safe equality `<=>` for Gutenberg (D41). Without a condition, matched rows are left as they are;
# - every MERGE deletes the rows that the source no longer holds (D39, D42), and an empty source stops the run instead of emptying the table; a source row with a null key stops the run too, because it would never match and would be inserted again at every run;
# - the counts of the MERGE are read from the Delta history of the table, from the most recent `MERGE` commit after the version read before the MERGE, so a commit written right after it (for example an `OPTIMIZE` of auto compaction) is not taken for it (D48); they are logged and returned. A MERGE that changes no row writes no new version.
# 
# Text rules (step 6.1, D51, D53, D56, D63): `normalize_title`, `normalize_name` and `similarity` are used by `nb_silver_linking`, which describes their rules, and by `nb_test_linking` (D62).

# CELL ********************

import logging
import re

import notebookutils
from delta.tables import DeltaTable
from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

BRONZE_LAKEHOUSE = "lh_bronze"  # same name in every workspace: the deployment creates it (D22)
DATE_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}")  # date folders of bronze (D16, D20)
STAGING_SCHEMA = "staging"      # Delta copy of the Open Library dumps in lh_silver (D28, D33)

# A matched row is updated when the source has a higher revision, or when one of the two is unknown (D40).
# Without the IS NULL tests, a comparison with null gives null, which the MERGE treats as false.
NEWER_REVISION = "s.revision > t.revision OR s.revision IS NULL OR t.revision IS NULL"

# Accented Latin letters, lower case, grouped by their base letter (D51). translate replaces one character with
# one character, so the letters that become two are replaced first, in TWO_LETTERS. The letters with a dot below
# (ḥ, ṣ, ṭ...) are those of the transliterations of Arabic and Sanskrit names, found by the first run of step 6.1;
# º and ª are the ordinal indicators of "Nº".
ACCENTED = {
    "a": "àáâãäåāăąª", "c": "çćĉċč", "d": "ďđðḍ", "e": "èéêëēĕėęě", "g": "ĝğġģ", "h": "ĥħḥ",
    "i": "ìíîïĩīĭįı", "j": "ĵ", "k": "ķ", "l": "ĺļľŀłḷ", "m": "ṃ", "n": "ñńņňŉṅṇ", "o": "òóôõöøōŏőº",
    "r": "ŕŗřṛ", "s": "śŝşšșṣ", "t": "ţťŧțṭ", "u": "ùúûüũūŭůűų", "w": "ŵ", "y": "ýÿŷ", "z": "źżžẓ",
}
ACCENTED_FROM = "".join(letters for letters in ACCENTED.values())
ACCENTED_TO = "".join(base * len(letters) for base, letters in ACCENTED.items())
TWO_LETTERS = {"æ": "ae", "œ": "oe", "ß": "ss", "þ": "th", "ĳ": "ij"}

SUBTITLE = r"(?s)[:;\r\n].*$"           # from the first colon, semicolon or line break to the end
# Known tails after a comma, to the end (D56): ", Complete", ", or <alternative title>", ", a Novel" and similar.
# Whole words in any case, so ", Orlando" or ", a Novella" are not tails. Group 1 is the tail, for the log.
TITLE_TAIL = r"(?is)\s*,\s*(complete|or|an?\s+(?:novel|romance|tale|story))\b.*$"
# A tail of D63 is cut only after some text of the title, so "Volume 1" alone is kept. The lookbehind does it inside
# the pattern: testing the result with when(), as for TITLE_TAIL, repeats the whole expression at every tail, and the
# plan of Spark would grow exponentially with the number of tails.
AFTER_TEXT = r"(?is)(?<=[^\s,.(\[\-–—])"
# Volume at the end (D63): ", vol. 1 of 2", " (Vol. 2 of 2)", ", Tome 1 ...", " [1/3]". A number must follow the word.
# "Part" and "Book" are left out: "Henry IV, Part 1" and "Part 2" are two works, not two volumes of one.
VOLUME_TAIL = (AFTER_TEXT + r"[\s,.\-–—]*(?:[(\[]?\s*\b(?:volumes?|vols?|tomes?)\b\.?\s*(?:\d+|[ivxlc]+)\b"
               r"|[(\[]\s*\d+\s*/\s*\d+\s*[)\]]).*$")
# "(Novel)" at the end (D63). Not every text in brackets: "(Play)" marks another work, an adaptation (D61).
NOVEL_TAIL = AFTER_TEXT + r"\s*[(\[]\s*(?:a\s+)?novel\s*[)\]]\s*$"
# ", and Other Stories", " & other tales and fables" (D63): one source often gives only the title story.
STORIES_TAIL = AFTER_TEXT + r"[\s,]*(?:\band|&)\s+other\s+(?:short\s+)?(?:stories|tales)\b.*$"
# Tails of D63 in the order they are cut, after TITLE_TAIL, with their label in the log.
MORE_TAILS = (("volume", VOLUME_TAIL), ("(novel)", NOVEL_TAIL), ("other stories", STORIES_TAIL))
LEADING_ARTICLE = r"^(?:the|a|an) "     # English articles, at the start of a normalised title
NAME_SUFFIX = r"(?i)^(?:jr|sr|ii|iii|iv)\.?$"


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


def latest_date_folder(folder: str, producer: str) -> str:
    """Name of the most recent date folder: ISO dates sort as text. producer is the notebook that fills folder."""
    dates = sorted(item.name.rstrip("/") for item in notebookutils.fs.ls(folder)
                   if item.isDir and DATE_FOLDER.fullmatch(item.name.rstrip("/")))
    if not dates:
        raise FileNotFoundError(f"No date folder in {folder}: run {producer} first")
    return dates[-1]


def staging_table(dump_name: str) -> str:
    """Name of the staging table of an Open Library dump, for example staging.ol_reading_log_raw."""
    return f"{STAGING_SCHEMA}.ol_{dump_name.replace('-', '_')}_raw"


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
    A null key never matches, so its row would be inserted again at every run: a source row with a null key stops
    the run.
    A source column missing from the table makes the MERGE fail: the schema is not changed silently.
    The counts come from the most recent MERGE commit after the version read before it, not from the last commit:
    a commit that Delta writes right after the MERGE, such as an OPTIMIZE of auto compaction, has no MERGE metrics
    (D48). No MERGE commit means that the MERGE changed no row.
    """
    if source.isEmpty():
        raise ValueError(f"{table}: empty source, the MERGE would delete every row (D42)")
    null_keys = source.filter(" OR ".join(f"{key} IS NULL" for key in keys)).count()
    if null_keys:
        raise ValueError(f"{table}: {null_keys} source rows with a null key, which would be inserted at every run")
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


def normalize(text: Column) -> Column:
    """Lower case, no accents, no punctuation, single spaces; null when nothing is left (step 6.1, D51)."""
    text = F.lower(text)
    # Combining marks: an accent written as a separate character after its letter (decomposed form), or the dot
    # that lower case adds to a Turkish capital İ. Removed first, so the letter is left alone.
    text = F.regexp_replace(text, r"\p{M}", "")
    for letter, letters in TWO_LETTERS.items():
        text = F.regexp_replace(text, letter, letters)
    text = F.translate(text, ACCENTED_FROM, ACCENTED_TO)
    text = F.regexp_replace(text, "&", " and ")
    # Apostrophes, and the modifier letters of transliterations (ʹ in Olʹga, ʻ for the Arabic ayn, ʾ for hamza),
    # which are letters for Unicode and would otherwise stay: o'brien and o’brien both become obrien.
    text = F.regexp_replace(text, r"['`’\u02B9-\u02BF]", "")
    # Any letter of any alphabet is kept, so a letter missing from ACCENTED stays and is counted (D51).
    text = F.trim(F.regexp_replace(text, r"[^\p{L}\p{N}]+", " "))
    return F.when(text != "", text)


def without_subtitle(title: Column) -> Column:
    """Title before the first colon, semicolon or line break; a title that starts with a separator is kept whole."""
    main = F.trim(F.regexp_replace(title, SUBTITLE, ""))
    return F.when(main != "", main).otherwise(title)


def without_known_tail(title: Column) -> Column:
    """Title without subtitle and without the known tail after a comma (D56); a title that is only a tail is kept."""
    main = without_subtitle(title)
    cut = F.trim(F.regexp_replace(main, TITLE_TAIL, ""))
    return F.when(cut != "", cut).otherwise(main)


def normalize_title(title: Column) -> Column:
    """Normalised title without subtitle, known tails (D56, D63) and leading English article.

    AFTER_TEXT takes a quote or an ellipsis for text, so the cuts of D63 can leave only punctuation, for example
    with a title that is "Volume 1" in quotes: the title is then normalised without them. The fallback is one
    coalesce at the end, not a test at every tail, so the plan of Spark does not grow with the tails.
    """
    main = without_known_tail(title)
    cut = main
    for _, pattern in MORE_TAILS:
        cut = F.regexp_replace(cut, pattern, "")
    return F.regexp_replace(F.coalesce(normalize(cut), normalize(main)), LEADING_ARTICLE, "")


def normalize_name(name: Column) -> tuple:
    """Normalised full name ("given names surname") and normalised surname, the last word of the surname part.

    Regular expressions are used instead of indexing the result of split: with ANSI mode on, an index out of the
    array raises an error.
    """
    plain = F.trim(F.regexp_replace(name, r"\s*\([^)]*\)", ""))           # no text in parentheses
    before_comma = F.trim(F.regexp_extract(plain, r"^([^,]*)", 1))
    after_comma = F.trim(F.regexp_extract(plain, r"^[^,]*,([^,]*)", 1))   # up to a second comma
    inverted = plain.contains(",") & (after_comma != "") & ~after_comma.rlike(NAME_SUFFIX)
    full = F.when(inverted, F.concat_ws(" ", after_comma, before_comma)).otherwise(before_comma)
    # The surname is the text before the comma in both cases; without a comma it is the whole name.
    last_word = F.regexp_extract(normalize(before_comma), r"(\S+)$", 1)
    return normalize(full), F.when(last_word != "", last_word)


def similarity(a: Column, b: Column) -> Column:
    """Normalised Levenshtein similarity (D53): 1 for equal texts, 0 when no character can be kept; null when a
    text is null. The normalisation never leaves an empty text, so the length of the longer text is never 0."""
    return 1 - F.levenshtein(a, b) / F.greatest(F.length(a), F.length(b))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
