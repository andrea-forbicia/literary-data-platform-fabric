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

# # nb_test_silver_merge
# 
# Tests the MERGE of the silver layer (steps 5.3.1 and 5.3.2) on a **synthetic second snapshot**, built by hand from the current tables and declared as such (step 5.3.3, D43). It runs the `merge_table` of `nb_silver_common` (D45), the same function that loads `dbo`, and compares its counts with the expected ones.
# 
# - **Input:** `dbo.ol_works`, `dbo.ol_work_authors`, `dbo.pg_books` and `dbo.pg_book_authors` of the default lakehouse, `lh_silver`, loaded by `nb_silver_openlibrary` and `nb_silver_gutenberg`. They are only read.
# - **Output:** none. The first snapshot is a copy of those tables in the schema `test`, recreated at every run; when every check passes, the copies and the schema are dropped. After a failed check they stay for inspection until the next run (D44). The notebook only drops tables of the schema `test`.
# 
# Cases of the synthetic second snapshot, chosen by key in a fixed order so that every run picks the same rows:
# 
# - **Open Library works** (D40, D42, D46): one new work (`/works/OLTESTW`, a key with no digits, which no real work has); two works with a higher revision and a changed title, updated; one with a lower revision and a changed title, not updated; one with a null revision and a changed title, updated; one with the same revision and a changed `first_publish_year`, as after a change of a rule of silver, updated; two works removed, deleted; one older copy of an updated work, dropped by `latest_revision` before the MERGE;
# - **Open Library bridge** (D39): the pairs of the removed works deleted; one author removed from a work with two or more authors, only that pair deleted; one pair of the new work inserted;
# - **Gutenberg books** (D41, D42): one new book (`ebook_id` -1, which no real book has); one changed title, updated; one language turned null, updated; one language null in both snapshots, not updated (null-safe equality); two books removed, deleted;
# - **Gutenberg authors** (D39, D41): the entries of the removed books deleted; one changed name, updated; one entry of the new book inserted;
# - **every table**: the same second snapshot merged again changes nothing and writes no new version (idempotence), except the work with a null revision, rewritten at every run as D40 accepts; an empty source, or a source row with a null key, stops the MERGE and leaves the table as it is (D42). When the `dbo` tables are too small to provide a case, the run stops at once with a message that says which one.
# 
# The second snapshot is built from the `dbo` tables, never from the copies it is merged into: a source that reads its own target would be recomputed after the MERGE and change again at every run.
# 
# A failed check is logged as `FAIL` and the run stops at the end with the list of failures.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from datetime import date, datetime

from delta.tables import DeltaTable
from pyspark.sql import functions as F

SOURCE_SCHEMA = "dbo"
TEST_SCHEMA = "test"  # the only schema whose tables this notebook drops (D44)
TABLES = ["ol_works", "ol_work_authors", "pg_books", "pg_book_authors"]
NEW_WORK_KEY = "/works/OLTESTW"  # synthetic: real work keys have digits between OL and W
NEW_EBOOK_ID = -1                # synthetic: real ebook IDs are positive
SUFFIX = " (synthetic)"          # appended to the changed texts
NO_CHANGE = {"version": None, "inserted": 0, "updated": 0, "deleted": 0}

logger = get_logger("nb_test_silver_merge")  # defined in nb_silver_common
failures = []


def test_table(name: str) -> str:
    """Name of the copy of a table in the schema test."""
    return f"{TEST_SCHEMA}.{name}"


def drop_test_tables() -> None:
    """Drop the copies of the schema test, and nothing else."""
    for name in TABLES:
        spark.sql(f"DROP TABLE IF EXISTS {test_table(name)}")


def check(what: str, actual, expected) -> None:
    """Log PASS or FAIL; a failure is collected, so every check runs before the notebook stops."""
    if actual == expected:
        logger.info("PASS %s: %s", what, actual)
    else:
        logger.error("FAIL %s: %s, expected %s", what, actual, expected)
        failures.append(what)


def check_counts(table: str, counts: dict, expected: dict) -> None:
    """Compare the counts returned by merge_table with the expected ones."""
    for name, value in expected.items():
        check(f"{table}, {name}", counts[name], value)


def value_of(table: str, condition, column: str):
    """Value of a column in the row that meets the condition; 'missing' when there is no such row."""
    rows = spark.table(table).filter(condition).select(column).collect()
    return rows[0][column] if rows else "missing"


def changed(text):
    """Changed text of the second snapshot; concat gives null for a null text, and so does this."""
    return None if text is None else text + SUFFIX


def require(condition: bool, message: str) -> None:
    """Stop with a clear message when the dbo tables cannot provide a case of the synthetic snapshot."""
    if not condition:
        raise ValueError(f"The dbo tables cannot provide the synthetic second snapshot: {message}")


def check_guard(source, table: str, keys: list, update_condition: str) -> None:
    """An empty source, or a source row with a null key, must stop the MERGE and leave the table as it is (D42)."""
    rows = spark.table(table).count()
    null_key = source.limit(1).withColumn(keys[0], F.lit(None).cast(source.schema[keys[0]].dataType))
    for case, bad_source in [("empty source", source.limit(0)), ("null key", null_key)]:
        try:
            merge_table(bad_source, table, keys, logger, update_condition=update_condition)
            check(f"{table}, {case} stops the MERGE", "no error", "ValueError")
        except ValueError as error:
            logger.info("Expected error: %s", error)
            check(f"{table}, {case} stops the MERGE", "ValueError", "ValueError")
    check(f"{table}, rows after the empty source and the null key", spark.table(table).count(), rows)


logger.info("SYNTHETIC DATA: the second snapshot of this test is built by hand (D43)")

# The first snapshot: a copy of the dbo tables; leftovers of a failed run are dropped first.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {TEST_SCHEMA}")
drop_test_tables()
for name in TABLES:
    spark.table(f"{SOURCE_SCHEMA}.{name}").write.format("delta").saveAsTable(test_table(name))
    logger.info("%s: first snapshot, %s rows copied from %s.%s",
                test_table(name), spark.table(test_table(name)).count(), SOURCE_SCHEMA, name)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Open Library works and bridge: the cases are chosen by key, in order, so every run picks the same rows.
# The second snapshot is built from dbo, which the test never changes: built from the test tables, it would be
# recomputed from the merged rows when Spark refreshes the cache after a write, and change again at every MERGE.
works = spark.table(f"{SOURCE_SCHEMA}.ol_works").cache()
pairs = spark.table(f"{SOURCE_SCHEMA}.ol_work_authors").cache()
pair_rows = pairs.count()
first = {row["work_key"]: row for row in works.collect()}  # the first snapshot, by key
pair_counts = {row["work_key"]: row["count"] for row in pairs.groupBy("work_key").count().collect()}

work_keys = sorted(first)
multi_author = next((key for key in work_keys if pair_counts.get(key, 0) >= 2), None)  # loses one author
require(multi_author is not None, "no work with two or more authors in dbo.ol_works")
others = [key for key in work_keys if key != multi_author and first[key]["revision"] is not None]
require(len(others) >= 7, f"{len(others)} works with a revision besides the one losing an author, 7 needed")
higher, lower, null_revision, removed, same_revision = others[0:2], others[2], others[3], others[4:6], others[6]
logger.info("Works: higher %s, lower %s, null revision %s, removed %s, same revision with a changed year %s, "
            "author removed from %s", higher, lower, null_revision, removed, same_revision, multi_author)
# The update condition of dbo.ol_works (D40, D46): every column except the key and the revision is compared.
work_condition = revision_condition([c for c in works.columns if c not in ("work_key", "revision")])

key, title, revision = F.col("work_key"), F.col("title"), F.col("revision")
year = F.col("first_publish_year")
works_second = (
    works
    .filter(~key.isin(removed))
    # Same revision, a derived column changed: what a change of the year rule of D34 does to a loaded row (D46).
    .withColumn("first_publish_year", F.when(key == same_revision, year + 1).otherwise(year))
    .withColumn("title", F.when(key.isin(*higher, lower, null_revision), F.concat(title, F.lit(SUFFIX)))
                .otherwise(title))
    .withColumn("revision", F.when(key.isin(higher), revision + 1)
                .when(key == lower, revision - 1)
                .when(key == null_revision, F.lit(None).cast("int"))
                .otherwise(revision))
    .unionByName(spark.createDataFrame(
        [(NEW_WORK_KEY, "Synthetic test work", "1900", 1900, 1, datetime(2026, 12, 1))], works.schema))
    .unionByName(works.filter(key == higher[0]))  # older copy of an updated work: the same key twice
)

# latest_revision must drop the older copy: one row per key.
works_source = latest_revision(works_second, "work_key", "works, second snapshot", logger)
check("works, source rows after latest_revision", works_source.count(), len(work_keys) - len(removed) + 1)

works_counts = merge_table(works_source, test_table("ol_works"), ["work_key"], logger, update_condition=work_condition)
check_counts("ol_works", works_counts, {"inserted": 1, "updated": len(higher) + 2, "deleted": len(removed),
                                        "rows": len(work_keys) - len(removed) + 1})

target = test_table("ol_works")
for work in higher:
    check(f"ol_works, higher revision {work}: revision", value_of(target, key == work, "revision"),
          first[work]["revision"] + 1)
    check(f"ol_works, higher revision {work}: title", value_of(target, key == work, "title"),
          changed(first[work]["title"]))
check(f"ol_works, lower revision {lower}: revision kept", value_of(target, key == lower, "revision"),
      first[lower]["revision"])
check(f"ol_works, lower revision {lower}: title kept", value_of(target, key == lower, "title"), first[lower]["title"])
check(f"ol_works, null revision {null_revision}: revision", value_of(target, key == null_revision, "revision"), None)
check(f"ol_works, null revision {null_revision}: title", value_of(target, key == null_revision, "title"),
      changed(first[null_revision]["title"]))
check(f"ol_works, same revision {same_revision}: first_publish_year",
      value_of(target, key == same_revision, "first_publish_year"), first[same_revision]["first_publish_year"] + 1)
check(f"ol_works, same revision {same_revision}: revision kept", value_of(target, key == same_revision, "revision"),
      first[same_revision]["revision"])
for work in removed:
    check(f"ol_works, removed {work}", value_of(target, key == work, "work_key"), "missing")
check("ol_works, new work", value_of(target, key == NEW_WORK_KEY, "work_key"), NEW_WORK_KEY)

# Bridge: the pairs of the removed works go, one author leaves a work, the new work gets one pair.
author = F.col("author_key")
authors_of_multi = sorted(row["author_key"] for row in pairs.filter(key == multi_author).collect())
kept_author, dropped_author = authors_of_multi[0], authors_of_multi[-1]
pairs_second = (
    pairs
    .filter(~key.isin(removed))
    .filter(~((key == multi_author) & (author == dropped_author)))
    .unionByName(spark.createDataFrame([(NEW_WORK_KEY, kept_author)], pairs.schema))
)
removed_pairs = sum(pair_counts.get(work, 0) for work in removed)
pairs_counts = merge_table(pairs_second, test_table("ol_work_authors"), ["work_key", "author_key"], logger)
check_counts("ol_work_authors", pairs_counts, {"inserted": 1, "updated": 0, "deleted": removed_pairs + 1,
                                               "rows": pair_rows - removed_pairs - 1 + 1})
target = test_table("ol_work_authors")
check(f"ol_work_authors, pair removed ({multi_author}, {dropped_author})",
      value_of(target, (key == multi_author) & (author == dropped_author), "author_key"), "missing")
check(f"ol_work_authors, pair kept ({multi_author}, {kept_author})",
      value_of(target, (key == multi_author) & (author == kept_author), "author_key"), kept_author)

# The same second snapshot again. Works: only the work with a null revision is rewritten, as D40 accepts; the bridge
# does not change and writes no new version. Then the guard on an empty source.
check_counts("ol_works, second MERGE",
             merge_table(works_source, test_table("ol_works"), ["work_key"], logger, update_condition=work_condition),
             {"inserted": 0, "updated": 1, "deleted": 0})
check_counts("ol_work_authors, second MERGE",
             merge_table(pairs_second, test_table("ol_work_authors"), ["work_key", "author_key"], logger), NO_CHANGE)
check_guard(works_source, test_table("ol_works"), ["work_key"], work_condition)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Gutenberg books and authors: no revision, so a row changes when a column differs with <=> (D41).
books = spark.table(f"{SOURCE_SCHEMA}.pg_books").cache()  # from dbo, as for the works
ebook = F.col("ebook_id")
picked = [row["ebook_id"] for row in books.filter(F.col("title").isNotNull() & F.col("language").isNotNull())
          .orderBy("ebook_id").limit(5).collect()]
require(len(picked) == 5, f"{len(picked)} books with a title and a language in dbo.pg_books, 5 needed")
title_changed, language_nulled, null_both, *removed_books = picked
logger.info("Books: title changed %s, language turned null %s, language null in both snapshots %s, removed %s",
            title_changed, language_nulled, null_both, removed_books)

# A null column in the first snapshot (the copy only), kept null in the second: with = instead of <=> it would
# count as changed.
DeltaTable.forName(spark, test_table("pg_books")).update(ebook == null_both, {"language": F.lit(None).cast("string")})
first_books = {row["ebook_id"]: row for row in books.filter(ebook.isin(picked)).collect()}
book_rows = books.count()

books_second = (
    books
    .filter(~ebook.isin(removed_books))
    .withColumn("title", F.when(ebook == title_changed, F.concat("title", F.lit(SUFFIX))).otherwise(F.col("title")))
    .withColumn("language", F.when(~ebook.isin(language_nulled, null_both), F.col("language")))  # else null
    .unionByName(spark.createDataFrame([(NEW_EBOOK_ID, "Synthetic test book", "en", date(2026, 12, 1))],
                                       books.schema))
)
book_condition = changed_condition([c for c in books.columns if c != "ebook_id"])
books_counts = merge_table(books_second, test_table("pg_books"), ["ebook_id"], logger, update_condition=book_condition)
check_counts("pg_books", books_counts, {"inserted": 1, "updated": 2, "deleted": len(removed_books),
                                        "rows": book_rows - len(removed_books) + 1})
target = test_table("pg_books")
check(f"pg_books, title changed {title_changed}", value_of(target, ebook == title_changed, "title"),
      changed(first_books[title_changed]["title"]))
check(f"pg_books, language turned null {language_nulled}", value_of(target, ebook == language_nulled, "language"),
      None)
for book in removed_books:
    check(f"pg_books, removed {book}", value_of(target, ebook == book, "ebook_id"), "missing")
check("pg_books, new book", value_of(target, ebook == NEW_EBOOK_ID, "ebook_id"), NEW_EBOOK_ID)

# Authors: the entries of the removed books go, one name changes, the new book gets one entry.
entries = spark.table(f"{SOURCE_SCHEMA}.pg_book_authors").cache()
entry_rows = entries.count()
position = F.col("author_position")
renamed = entries.filter(~ebook.isin(removed_books) & F.col("name").isNotNull()) \
                 .orderBy("ebook_id", "author_position").first()
require(renamed is not None, "no author entry with a name outside the removed books in dbo.pg_book_authors")
is_renamed = (ebook == renamed["ebook_id"]) & (position == renamed["author_position"])
entries_second = (
    entries
    .filter(~ebook.isin(removed_books))
    .withColumn("name", F.when(is_renamed, F.concat("name", F.lit(SUFFIX))).otherwise(F.col("name")))
    .unionByName(spark.createDataFrame([(NEW_EBOOK_ID, 1, "Synthetic, Author", None, None, None, None)],
                                       entries.schema))
)
removed_entries = entries.filter(ebook.isin(removed_books)).count()
entry_keys = ["ebook_id", "author_position"]
entry_condition = changed_condition([c for c in entries.columns if c not in entry_keys])
entries_counts = merge_table(entries_second, test_table("pg_book_authors"), entry_keys, logger,
                             update_condition=entry_condition)
check_counts("pg_book_authors", entries_counts, {"inserted": 1, "updated": 1, "deleted": removed_entries,
                                                 "rows": entry_rows - removed_entries + 1})
check(f"pg_book_authors, name changed ({renamed['ebook_id']}, {renamed['author_position']})",
      value_of(test_table("pg_book_authors"), is_renamed, "name"), changed(renamed["name"]))

# The same second snapshot again, then the guard on an empty source.
check_counts("pg_books, second MERGE",
             merge_table(books_second, test_table("pg_books"), ["ebook_id"], logger, update_condition=book_condition),
             NO_CHANGE)
check_counts("pg_book_authors, second MERGE",
             merge_table(entries_second, test_table("pg_book_authors"), entry_keys, logger,
                         update_condition=entry_condition),
             NO_CHANGE)
check_guard(books_second, test_table("pg_books"), ["ebook_id"], book_condition)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Result: a failure keeps the copies for inspection (D44); success drops them and the empty schema.
for df in (works, pairs, books, entries):
    df.unpersist()
if failures:
    raise AssertionError(f"{len(failures)} checks failed: {failures}. "
                         f"The tables of the schema {TEST_SCHEMA} are kept for inspection.")
drop_test_tables()
spark.sql(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA}")  # without CASCADE: it fails if the schema still holds a table
logger.info("Every check passed; the schema %s and its tables are dropped", TEST_SCHEMA)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
