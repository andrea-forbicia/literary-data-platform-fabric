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

# # nb_silver_linking
# 
# Links the Project Gutenberg books to the Open Library works of the subset (phase 6).
# 
# - **Input:** tables `dbo.pg_books`, `dbo.pg_book_authors`, `dbo.ol_works`, `dbo.ol_work_authors` and `dbo.ol_authors` of the default lakehouse, `lh_silver`.
# - **Output:** for now (steps 6.1 and 6.2) none: the normalised titles and author names and the candidate pairs of the blocking stay in the session, and the run logs their counts. The table `dbo.work_book_links` is written from step 6.5.
# 
# Normalisation rules (step 6.1), the same for both sources:
# 
# - only the Gutenberg entries without a role count as authors (D50); a book without one has no author to compare;
# - a title keeps only the text before the first colon, semicolon or line break, which holds the subtitle; when nothing is left, the whole title is kept;
# - text is lower case; combining marks are removed, then accented Latin letters become their base letter with `translate`, and æ, œ, ß, þ and ĳ become two letters (D51); `&` becomes `and`; apostrophes and the modifier letters of transliterations (`ʹ`, `ʻ`, `ʾ`) are removed (`o'brien` becomes `obrien`); every other character that is not a letter or a digit becomes a space; spaces are reduced to one; an empty result is null;
# - a leading English article (`the`, `a`, `an`) is removed from titles;
# - in a name, text in parentheses is removed: Gutenberg writes there the full form of initials, for example `Lewis, C. S. (Clive Staples)`, while Open Library usually keeps the initials;
# - a name with a comma is read as `Surname, Given names[, anything else]` and becomes `given names surname`; what follows a second comma (a title such as `Baron`) is dropped; a name whose only text after the comma is a suffix (`Jr.`, `Sr.`, `II`, `III`, `IV`) is read as a name without a comma; a name without a comma is kept in its order;
# - the surname used by the blocking (D52) is the last word of the normalised surname part: `Doyle, Arthur Conan` and `Arthur Conan Doyle` both give `doyle`;
# - the values that still hold non-ASCII characters after the normalisation are counted, with the most frequent characters (D51).
#
# Blocking rules (step 6.2, D52):
#
# - the blocking key of an author is the Soundex code of the normalised surname, computed with the native `soundex` function; a surname that does not start with a letter from a to z (for example in Cyrillic) is kept unchanged as its own key;
# - a (book, work) pair is a candidate when at least one author of the book and one author of the work have the same key; a pair that shares several keys is kept once;
# - an author without a surname gives no key, so a book or a work without one has no candidate;
# - the run logs the candidate pairs against the full cross product, the largest blocks and the works left without a candidate.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import logging

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

# Silver tables in the default lakehouse, lh_silver.
PG_BOOKS_TABLE = "dbo.pg_books"
PG_AUTHORS_TABLE = "dbo.pg_book_authors"
OL_WORKS_TABLE = "dbo.ol_works"
OL_WORK_AUTHORS_TABLE = "dbo.ol_work_authors"
OL_AUTHORS_TABLE = "dbo.ol_authors"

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
LEADING_ARTICLE = r"^(?:the|a|an) "     # English articles, at the start of a normalised title
NAME_SUFFIX = r"(?i)^(?:jr|sr|ii|iii|iv)\.?$"
NON_ASCII = r"[^\x00-\x7F]"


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


def normalize_title(title: Column) -> Column:
    """Normalised title without subtitle and leading English article."""
    main = F.trim(F.regexp_replace(title, SUBTITLE, ""))
    main = F.when(main != "", main).otherwise(title)  # a title that starts with a separator is kept whole
    text = F.regexp_replace(normalize(main), LEADING_ARTICLE, "")
    return F.when(text != "", text)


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


def log_non_ascii(df: DataFrame, raw: str, normalized: str, label: str, logger: logging.Logger) -> None:
    """Count the normalised values that still hold non-ASCII characters, with the most frequent ones (D51)."""
    left = df.filter(F.col(normalized).rlike(NON_ASCII))
    count = left.count()
    if not count:
        logger.info("%s: no non-ASCII character left after the normalisation", label)
        return
    characters = (left
                  .select(F.explode(F.split(F.regexp_replace(normalized, r"[\x00-\x7F]", ""), "")).alias("c"))
                  .filter(F.col("c") != "")
                  .groupBy("c").count().orderBy(F.desc("count")).limit(10).collect())
    examples = [(row[raw], row[normalized]) for row in left.orderBy(raw).limit(5).collect()]
    logger.warning("%s: %s values still hold non-ASCII characters, most frequent %s, for example %s", label, count,
                   [(row["c"], row["count"]) for row in characters], examples)


def log_examples(df: DataFrame, raw: str, normalized: str, label: str, logger: logging.Logger) -> None:
    """Log a few values whose source text has an accent or a comma, with their normalised form."""
    rows = (df.filter(F.col(raw).rlike(NON_ASCII) | F.col(raw).contains(","))
            .orderBy(raw).limit(5).collect())
    logger.info("%s, examples: %s", label, [(row[raw], row[normalized]) for row in rows])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.1, Gutenberg: normalised titles of every book, normalised names of the entries without a role (D50).
logger = get_logger("nb_silver_linking")

context = notebookutils.runtime.context
logger.info("Workspace %s (%s), default lakehouse %s",
            context["currentWorkspaceName"], context["currentWorkspaceId"], context["defaultLakehouseName"])

pg_titles = (spark.table(PG_BOOKS_TABLE)
             .select("ebook_id", "title", normalize_title(F.col("title")).alias("title_norm")))

pg_name_norm, pg_surname_norm = normalize_name(F.col("name"))
pg_names = (spark.table(PG_AUTHORS_TABLE)
            .filter(F.col("role").isNull())
            .select("ebook_id", "author_position", "name", "birth_year", "death_year",
                    pg_name_norm.alias("name_norm"), pg_surname_norm.alias("surname_norm")))

titles = pg_titles.agg(F.count(F.lit(1)).alias("books"),
                       F.sum(F.when(F.col("title_norm").isNull(), 1).otherwise(0)).alias("empty")).first()
names = pg_names.agg(F.count(F.lit(1)).alias("entries"),
                     F.countDistinct("ebook_id").alias("books"),
                     F.sum(F.when(F.col("name_norm").isNull(), 1).otherwise(0)).alias("empty"),
                     F.sum(F.when(F.col("surname_norm").isNull(), 1).otherwise(0)).alias("no_surname")).first()
logger.info("Gutenberg: %s books, %s with an empty normalised title; %s author entries without a role in %s books "
            "(%s books without an author, D50), %s with an empty normalised name, %s without a surname",
            titles["books"], titles["empty"], names["entries"], names["books"], titles["books"] - names["books"],
            names["empty"], names["no_surname"])

log_examples(pg_titles, "title", "title_norm", "Gutenberg titles", logger)
log_examples(pg_names, "name", "name_norm", "Gutenberg names", logger)
log_non_ascii(pg_titles, "title", "title_norm", "Gutenberg titles", logger)
log_non_ascii(pg_names, "name", "name_norm", "Gutenberg names", logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.1, Open Library: normalised titles of the works of the subset, normalised names of their authors.
# Left join: a pair of the bridge whose author is not in ol_authors stays (D35), with no name to compare.
ol_titles = (spark.table(OL_WORKS_TABLE)
             .select("work_key", "title", "first_publish_year", normalize_title(F.col("title")).alias("title_norm")))

ol_name_norm, ol_surname_norm = normalize_name(F.col("name"))
ol_names = (spark.table(OL_WORK_AUTHORS_TABLE)
            .join(spark.table(OL_AUTHORS_TABLE), "author_key", "left")
            .select("work_key", "author_key", "name", "birth_year", "death_year",
                    ol_name_norm.alias("name_norm"), ol_surname_norm.alias("surname_norm")))

titles = ol_titles.agg(F.count(F.lit(1)).alias("works"),
                       F.sum(F.when(F.col("title_norm").isNull(), 1).otherwise(0)).alias("empty")).first()
names = ol_names.agg(
    F.count(F.lit(1)).alias("pairs"),
    F.sum(F.when(F.col("name").isNull(), 1).otherwise(0)).alias("without_name"),
    F.sum(F.when(F.col("name").isNotNull() & F.col("name_norm").isNull(), 1).otherwise(0)).alias("empty"),
    F.countDistinct(F.when(F.col("surname_norm").isNotNull(), F.col("work_key"))).alias("works_with_surname"),
).first()
logger.info("Open Library: %s works, %s with an empty normalised title; %s work-author pairs, %s without a name "
            "(author missing from %s or without name), %s with an empty normalised name; %s works with at least "
            "one author surname, %s without",
            titles["works"], titles["empty"], names["pairs"], names["without_name"], OL_AUTHORS_TABLE,
            names["empty"], names["works_with_surname"], titles["works"] - names["works_with_surname"])

log_examples(ol_titles, "title", "title_norm", "Open Library titles", logger)
log_examples(ol_names.filter(F.col("name").isNotNull()), "name", "name_norm", "Open Library names", logger)
log_non_ascii(ol_titles, "title", "title_norm", "Open Library titles", logger)
log_non_ascii(ol_names.filter(F.col("name").isNotNull()), "name", "name_norm", "Open Library names", logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.2: blocking on the Soundex code of the author surname (D52). One row per (book or work, key): a book with
# two authors whose surnames share a code counts once in that block.
pg_keys = (pg_names.filter(F.col("surname_norm").isNotNull())
           .select("ebook_id", "surname_norm", F.soundex("surname_norm").alias("block_key")))
ol_keys = (ol_names.filter(F.col("surname_norm").isNotNull())
           .select("work_key", "surname_norm", F.soundex("surname_norm").alias("block_key")))

# A pair that shares several keys (two co-authors, or two surnames with the same code) is kept once.
candidates = (pg_keys.select("ebook_id", "block_key").distinct()
              .join(ol_keys.select("work_key", "block_key").distinct(), "block_key")
              .select("ebook_id", "work_key").distinct()
              .cache())

pg_with_key = pg_keys.select(F.countDistinct("ebook_id")).first()[0]
ol_with_key = ol_keys.select(F.countDistinct("work_key")).first()[0]
cross_product = pg_with_key * ol_with_key
counts = candidates.agg(F.count(F.lit(1)).alias("pairs"),
                        F.countDistinct("ebook_id").alias("books"),
                        F.countDistinct("work_key").alias("works")).first()
logger.info("Blocking: %s candidate pairs out of %s in the cross product (%s books with a surname x %s works with "
            "a surname), reduction ratio %.6f; %s books and %s works with at least one candidate",
            counts["pairs"], cross_product, pg_with_key, ol_with_key,
            1 - counts["pairs"] / cross_product if cross_product else 0.0, counts["books"], counts["works"])

# Size of a block: books with the key times works with the key. The examples show which surnames share a code.
blocks = (pg_keys.groupBy("block_key")
          .agg(F.countDistinct("ebook_id").alias("books"),
               F.slice(F.sort_array(F.collect_set("surname_norm")), 1, 5).alias("pg_surnames"))
          .join(ol_keys.groupBy("block_key")
                .agg(F.countDistinct("work_key").alias("works"),
                     F.sort_array(F.collect_set("surname_norm")).alias("ol_surnames")), "block_key")
          .withColumn("pairs", F.col("books") * F.col("works")))
largest = blocks.orderBy(F.desc("pairs"), "block_key").limit(5).collect()
logger.info("Blocking: %s blocks shared by both sources, largest %s",
            blocks.count(), [(row["block_key"], row["books"], row["works"], row["pairs"], row["ol_surnames"],
                              row["pg_surnames"]) for row in largest])

# Works without a candidate can never be matched: no threshold of step 6.3 brings them back.
work_authors = (ol_names.groupBy("work_key")
                .agg(F.concat_ws("; ", F.sort_array(F.collect_list("name"))).alias("authors")))
missed = ol_titles.join(candidates, "work_key", "left_anti").join(work_authors, "work_key", "left")
missed_count = missed.count()
logger.info("Blocking: %s works without a candidate, for example %s", missed_count,
            [(row["work_key"], row["title"], row["authors"]) for row in missed.orderBy("work_key").limit(10).collect()])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
