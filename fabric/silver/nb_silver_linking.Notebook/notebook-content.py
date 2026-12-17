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
# - **Output:** table `dbo.work_book_links` of `lh_silver`, one row per kept match (step 6.5, D59). The normalised titles and names, the candidate pairs, their similarities and the pairs that are not kept stay in the session, and the run logs their counts.
# 
# Normalisation rules (step 6.1), the same for both sources:
# 
# - only the Gutenberg entries without a role count as authors (D50); a book without one has no author to compare;
# - a title keeps only the text before the first colon, semicolon or line break, which holds the subtitle; when nothing is left, the whole title is kept;
# - a title then loses a known tail after a comma, to the end: `, complete`, `, or ...` (an alternative title), `, a novel`, `, a romance`, `, a tale`, `, a story` (also with `an`), as whole words in any case; when nothing is left, the title is kept (D56);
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
#
# Similarity rules (step 6.3, D53, D54):
#
# - the similarity of two normalised texts is `1 - levenshtein(a, b) / greatest(length(a), length(b))`: 1 for equal texts, 0 when no character can be kept;
# - every candidate pair gets the similarity of the two titles and the similarity of the most similar pair of author names, over every author of the book (D50) and every author of the work, not only those of the shared block;
# - the run logs the distribution of both similarities, the best title of each work, a few pairs with a partial title match and how often the years of the most similar authors agree; the weights of the score and the threshold are chosen on these numbers (D54);
# - a pair is vetoed when a year of its most similar authors (birth or death) is known in both sources and differs by more than one year, and no year known in both agrees within one year; a missing year never vetoes a pair, and one agreeing year keeps it (D55). The run logs how many pairs the veto discards and every pair with title similarity >= 0.9 that it discards or whose author similarity is below 0.9;
# - the score of a pair is `TITLE_WEIGHT * title similarity + (1 - TITLE_WEIGHT) * author similarity`, with `TITLE_WEIGHT` = 0.7 (D54); the run logs the distribution of the scores of the pairs not vetoed, the lowest scores among the pairs with title similarity >= 0.9 and the highest among the others, where the threshold will fall;
# - a pair is a match when it is not vetoed, its title similarity is at least `TITLE_MINIMUM` (0.9) and its score at least `SCORE_THRESHOLD` (0.8) (D54): the title decides whether it is the same work, the score with the author confirms the person. The run logs the matches, the works and books they link, how many works match several books and how many books match several works (the case of step 6.4), and the pairs that miss only one of the two thresholds.
#
# Several matches (step 6.4, D58):
#
# - among the matches, a pair is kept only when its title similarity is the highest among the matches of its work and also among the matches of its book; ties are kept, so a work keeps every book with the same best title (volumes, duplicates);
# - the run logs the matches kept and dropped, with every dropped pair, and the works and books still matched several times.
#
# Load (step 6.5, D59):
#
# - `dbo.work_book_links` holds `work_key`, `ebook_id`, `score` and `match_rule`, the rule that produced the pair, built from the constants of this notebook;
# - the table is overwritten in full at every run, because it is derived in full from silver and the rules: it is created empty when missing, then its rows are replaced with `writeTo(...).overwrite`, which keeps the schema of the table, so a different schema makes the write fail (`saveAsTable` with `mode("overwrite")` would replace the table with its schema);
# - an empty result, a null key or a repeated (`work_key`, `ebook_id`) pair stops the run before the write;
# - after the write, the new version is compared with the previous one through Delta time travel: the run logs the pairs added, removed and with a changed score.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import logging

from pyspark.sql import Column, DataFrame, Window
from pyspark.sql import functions as F

# Silver tables in the default lakehouse, lh_silver.
PG_BOOKS_TABLE = "dbo.pg_books"
PG_AUTHORS_TABLE = "dbo.pg_book_authors"
OL_WORKS_TABLE = "dbo.ol_works"
OL_WORK_AUTHORS_TABLE = "dbo.ol_work_authors"
OL_AUTHORS_TABLE = "dbo.ol_authors"
LINKS_TABLE = "dbo.work_book_links"     # output, overwritten at every run (D59)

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
LEADING_ARTICLE = r"^(?:the|a|an) "     # English articles, at the start of a normalised title
NAME_SUFFIX = r"(?i)^(?:jr|sr|ii|iii|iv)\.?$"
NON_ASCII = r"[^\x00-\x7F]"
YEAR_TOLERANCE = 1                      # years of the same author may differ by this much (D55)
TITLE_WEIGHT = 0.7                      # weight of the title similarity in the score; the author has the rest (D54)
TITLE_MINIMUM = 0.9                     # a match needs at least this title similarity... (D54)
SCORE_THRESHOLD = 0.8                   # ...and at least this score (D54)
# Rule that produced a pair, stored in work_book_links.match_rule (D59): the thresholds of D54, the veto of D55
# and the best title of D58. Built from the constants, so a change of a threshold changes the text too.
MATCH_RULE = (f"title>={TITLE_MINIMUM:.2f};score>={SCORE_THRESHOLD:.2f};title_weight={TITLE_WEIGHT:.2f};"
              f"year_veto={YEAR_TOLERANCE};best_title")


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


def title_tail(title: Column) -> Column:
    """The known tail after a comma that normalize_title removes (D56), lower case with single spaces; "" if none."""
    return F.regexp_replace(F.lower(F.regexp_extract(without_subtitle(title), TITLE_TAIL, 1)), r"\s+", " ")


def normalize_title(title: Column) -> Column:
    """Normalised title without subtitle, known tail after a comma (D56) and leading English article."""
    main = without_subtitle(title)
    cut = F.trim(F.regexp_replace(main, TITLE_TAIL, ""))
    main = F.when(cut != "", cut).otherwise(main)      # a title that is only a tail is kept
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


def log_title_tails(df: DataFrame, label: str, logger: logging.Logger) -> None:
    """Count the titles that lose a known tail after a comma (D56), per tail, with a few examples."""
    tails = df.withColumn("tail", title_tail(F.col("title"))).filter(F.col("tail") != "")
    counts = tails.groupBy("tail").count().orderBy(F.desc("count"), "tail").collect()
    examples = tails.orderBy("title").limit(5).collect()
    logger.info("%s: %s titles lose a tail after a comma, per tail %s, for example %s", label,
                sum(row["count"] for row in counts), [(row["tail"], row["count"]) for row in counts],
                [(row["title"], row["title_norm"]) for row in examples])


def similarity(a: Column, b: Column) -> Column:
    """Normalised Levenshtein similarity (D53): 1 for equal texts, 0 when no character can be kept; null when a
    text is null. The normalisation never leaves an empty text, so the length of the longer text is never 0."""
    return 1 - F.levenshtein(a, b) / F.greatest(F.length(a), F.length(b))


def log_histogram(df: DataFrame, column: str, label: str, logger: logging.Logger, buckets: int = 10) -> None:
    """Count the values between 0 and 1 in buckets of 1 / buckets; exactly 1 has its own bucket, null is logged as
    None. The value is multiplied by an integer, not divided by the width, so 0.85 falls in the bucket 0.85."""
    bucket = F.when(F.col(column) == 1, F.lit(1.0)).otherwise(F.floor(F.col(column) * buckets) / buckets)
    rows = df.groupBy(bucket.alias("bucket")).count().orderBy("bucket").collect()
    logger.info("%s, pairs per bucket: %s", label,
                [(None if row["bucket"] is None else round(row["bucket"], 2), row["count"]) for row in rows])


def log_year_agreement(df: DataFrame, year: str, label: str, logger: logging.Logger) -> None:
    """How many pairs have the year in both sources, and how many of them differ by at most one year."""
    pg, ol = F.col(f"pg_{year}"), F.col(f"ol_{year}")
    both = pg.isNotNull() & ol.isNotNull()
    row = df.agg(F.count(F.lit(1)).alias("pairs"),
                 F.count(F.when(both, 1)).alias("both"),
                 F.count(F.when(both & (F.abs(pg - ol) <= YEAR_TOLERANCE), 1)).alias("agree")).first()
    logger.info("%s, %s: %s pairs, %s with the year in both sources, %s of them within %s year, %s further apart",
                label, year, row["pairs"], row["both"], row["agree"], YEAR_TOLERANCE, row["both"] - row["agree"])


def log_several_matches(df: DataFrame, label: str, logger: logging.Logger) -> None:
    """Count the works matched by several books and the books matched by several works, with examples.

    The title of the key is the same on every row of a group; each match on the other side keeps its own title.
    """
    for key, key_title, other, other_title, text in (
            ("work_key", "ol_title_raw", "ebook_id", "pg_title_raw", "Works with several books"),
            ("ebook_id", "pg_title_raw", "work_key", "ol_title_raw", "Books with several works")):
        several = (df.groupBy(key)
                   .agg(F.count(F.lit(1)).alias("matches"),
                        F.first(key_title).alias("title"),
                        F.sort_array(F.collect_list(F.struct(other, other_title))).alias("others"))
                   .filter(F.col("matches") > 1))
        rows = several.orderBy(F.desc("matches"), key).limit(10).collect()
        logger.info("%s%s: %s, for example %s", label, text, several.count(),
                    [(row[key], row["title"], [(match[0], match[1]) for match in row["others"]]) for row in rows])


def year_conflict() -> Column:
    """True when a year of the most similar authors (birth or death) is known in both sources and differs by more
    than YEAR_TOLERANCE, and no year is known in both and agrees (D55). One agreeing year keeps the pair. A missing
    year gives False, never null: every comparison starts from isNotNull."""
    conflicts, agreements = [], []
    for year in ("birth_year", "death_year"):
        pg, ol = F.col(f"pg_{year}"), F.col(f"ol_{year}")
        both = pg.isNotNull() & ol.isNotNull()
        conflicts.append(both & (F.abs(pg - ol) > YEAR_TOLERANCE))
        agreements.append(both & (F.abs(pg - ol) <= YEAR_TOLERANCE))
    return (conflicts[0] | conflicts[1]) & ~(agreements[0] | agreements[1])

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
log_title_tails(pg_titles, "Gutenberg titles", logger)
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
log_title_tails(ol_titles, "Open Library titles", logger)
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

# CELL ********************

# Step 6.3: the two similarities of every candidate pair (D53). The score combines them with weights chosen on the
# distribution logged here (D54).
pairs = (candidates
         .join(pg_titles.select("ebook_id", F.col("title").alias("pg_title_raw"), F.col("title_norm").alias("pg_title")),
               "ebook_id")
         .join(ol_titles.select("work_key", F.col("title").alias("ol_title_raw"), F.col("title_norm").alias("ol_title")),
               "work_key")
         .withColumn("title_similarity", similarity(F.col("pg_title"), F.col("ol_title"))))

# Every author of the book against every author of the work. The max of a struct compares its fields in order,
# so it keeps the most similar pair with its names and years; ties are broken by the following fields.
author_pairs = (candidates
                .join(pg_names.filter(F.col("name_norm").isNotNull())
                      .select("ebook_id", F.col("name_norm").alias("pg_name"),
                              F.col("birth_year").alias("pg_birth_year"), F.col("death_year").alias("pg_death_year")),
                      "ebook_id")
                .join(ol_names.filter(F.col("name_norm").isNotNull())
                      .select("work_key", F.col("name_norm").alias("ol_name"),
                              F.col("birth_year").alias("ol_birth_year"), F.col("death_year").alias("ol_death_year")),
                      "work_key")
                .withColumn("author_similarity", similarity(F.col("pg_name"), F.col("ol_name"))))
best_authors = (author_pairs.groupBy("ebook_id", "work_key")
                .agg(F.max(F.struct("author_similarity", "pg_name", "ol_name", "pg_birth_year", "pg_death_year",
                                    "ol_birth_year", "ol_death_year")).alias("best"))
                .select("ebook_id", "work_key", "best.*"))

# Left join: a candidate pair always has an author on both sides (it shares a surname), so a null author similarity
# would be an error of the code, and is counted instead of being dropped.
similarities = pairs.join(best_authors, ["ebook_id", "work_key"], "left").cache()

counts = similarities.agg(F.count(F.lit(1)).alias("pairs"),
                          F.count(F.when(F.col("title_similarity").isNull(), 1)).alias("no_title"),
                          F.count(F.when(F.col("author_similarity").isNull(), 1)).alias("no_author")).first()
logger.info("Similarities: %s candidate pairs, %s without a title similarity, %s without an author similarity",
            counts["pairs"], counts["no_title"], counts["no_author"])

log_histogram(similarities, "title_similarity", "Title similarity", logger)
log_histogram(similarities, "author_similarity", "Author similarity", logger)

# Joint view: a high author with a low title is the same author with another work, the case the weights must reject.
high_title, high_author = F.col("title_similarity") >= 0.9, F.col("author_similarity") >= 0.9
joint = similarities.agg(
    F.count(F.when(high_title & high_author, 1)).alias("both_high"),
    F.count(F.when(high_title & ~high_author, 1)).alias("title_only"),
    F.count(F.when(~high_title & high_author, 1)).alias("author_only"),
    F.count(F.when(~high_title & ~high_author, 1)).alias("neither")).first()
logger.info("Similarities >= 0.9: title and author %s, title only %s, author only %s, neither %s",
            joint["both_high"], joint["title_only"], joint["author_only"], joint["neither"])

# Best title of each work: how many works have a candidate with an equal or almost equal title.
best_titles = similarities.groupBy("work_key").agg(F.max("title_similarity").alias("title_similarity"))
log_histogram(best_titles, "title_similarity", "Best title similarity of each work", logger)

# Partial title matches, where the threshold will fall: the most similar titles below 0.9.
partial = (similarities.filter((F.col("title_similarity") >= 0.5) & (F.col("title_similarity") < 0.9))
           .orderBy(F.desc("title_similarity"), "work_key", "ebook_id").limit(15).collect())
logger.info("Partial title matches (0.5 to 0.9), most similar first: %s",
            [(row["ol_title_raw"], row["pg_title_raw"], round(row["title_similarity"], 2), row["ol_name"],
              row["pg_name"], round(row["author_similarity"], 2)) for row in partial])

# Years of the most similar authors: over every pair, and over the pairs with a title similarity of at least 0.9,
# most of which should be true matches. The use of the years in the score is decided on these counts.
for year in ("birth_year", "death_year"):
    log_year_agreement(similarities, year, "All candidate pairs", logger)
    log_year_agreement(similarities.filter(high_title), year, "Pairs with title similarity >= 0.9", logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.3: veto on the years of the most similar authors (D55). The veto is a column, not a filter, so the vetoed
# pairs stay visible for the checks of steps 6.6 and 6.7.
vetoed = similarities.withColumn("year_conflict", year_conflict()).cache()

veto = vetoed.agg(
    F.count(F.when(F.col("year_conflict"), 1)).alias("all"),
    F.count(F.when(F.col("year_conflict") & high_title, 1)).alias("title_high"),
    F.count(F.when(F.col("year_conflict") & ~high_title & high_author, 1)).alias("author_only")).first()
logger.info("Year veto: %s of %s pairs vetoed; %s with title similarity >= 0.9, %s with only the author >= 0.9",
            veto["all"], vetoed.count(), veto["title_high"], veto["author_only"])

# The pairs with an equal or almost equal title that a weak author or the veto may lose: each one is checked by
# hand before the weight and the threshold are chosen.
to_check = (vetoed.filter(high_title & (F.col("year_conflict") | ~high_author))
            .orderBy("work_key", "ebook_id").collect())
logger.info("Pairs with title similarity >= 0.9 and a year conflict or an author similarity below 0.9: %s",
            [(row["work_key"], row["ebook_id"], row["ol_title_raw"], row["pg_title_raw"], row["ol_name"],
              row["pg_name"], round(row["author_similarity"], 2), (row["ol_birth_year"], row["ol_death_year"]),
              (row["pg_birth_year"], row["pg_death_year"]), row["year_conflict"]) for row in to_check])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.3: score of every pair (D54). The vetoed pairs keep their score, so the checks can see what the veto cut.
scored = vetoed.withColumn(
    "score", TITLE_WEIGHT * F.col("title_similarity") + (1 - TITLE_WEIGHT) * F.col("author_similarity")).cache()
kept = scored.filter(~F.col("year_conflict"))

log_histogram(kept, "score", "Score of the pairs not vetoed", logger, buckets=20)

# Around the threshold: the weakest pairs with an equal or almost equal title, and the strongest of the others.
weakest = kept.filter(high_title).orderBy("score", "work_key", "ebook_id").limit(10).collect()
strongest = kept.filter(~high_title).orderBy(F.desc("score"), "work_key", "ebook_id").limit(10).collect()
for label, rows in (("Lowest scores with title similarity >= 0.9", weakest),
                    ("Highest scores with title similarity < 0.9", strongest)):
    logger.info("%s: %s", label,
                [(row["ol_title_raw"], row["pg_title_raw"], row["ol_name"], row["pg_name"],
                  round(row["title_similarity"], 2), round(row["author_similarity"], 2), round(row["score"], 3))
                 for row in rows])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.3: matches (D54, D55). Not vetoed, title similarity at least TITLE_MINIMUM and score at least
# SCORE_THRESHOLD. The decision is a column, so the pairs that miss it stay visible for the checks of 6.6 and 6.7.
title_ok = F.col("title_similarity") >= TITLE_MINIMUM
score_ok = F.col("score") >= SCORE_THRESHOLD
decided = scored.withColumn("is_match", ~F.col("year_conflict") & title_ok & score_ok).cache()
matches = decided.filter("is_match")

counts = matches.agg(F.count(F.lit(1)).alias("pairs"),
                     F.countDistinct("work_key").alias("works"),
                     F.countDistinct("ebook_id").alias("books")).first()
total_works = ol_titles.count()
logger.info("Matches: %s pairs, %s of %s works and %s books linked; title >= %s and score >= %s, not vetoed",
            counts["pairs"], counts["works"], total_works, counts["books"], TITLE_MINIMUM, SCORE_THRESHOLD)

# Several matches on one side: a work with several books (editions, volumes) or a book with several works.
# How to keep them is the rule of step 6.4; here they are only counted, with examples.
log_several_matches(matches, "", logger)

# Near misses: not vetoed, and only one of the two thresholds reached.
for label, condition in (("Title reached, score below", title_ok & ~score_ok),
                         ("Score reached, title below", ~title_ok & score_ok)):
    near = (decided.filter(~F.col("year_conflict") & condition)
            .orderBy(F.desc("score"), "work_key", "ebook_id"))
    rows = near.limit(15).collect()
    logger.info("%s: %s pairs, for example %s", label, near.count(),
                [(row["ol_title_raw"], row["pg_title_raw"], row["ol_name"], row["pg_name"],
                  round(row["title_similarity"], 2), round(row["author_similarity"], 2), round(row["score"], 3))
                 for row in rows])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.4: several matches (D58). Both maxima are computed on the matches only, so a pair below the thresholds
# never removes a match, and both are compared at the same time: the order of the two directions does not matter.
by_work = Window.partitionBy("work_key")
by_book = Window.partitionBy("ebook_id")
ranked = (matches
          .withColumn("work_best_title", F.max("title_similarity").over(by_work))
          .withColumn("book_best_title", F.max("title_similarity").over(by_book)))
is_best = ((F.col("title_similarity") == F.col("work_best_title"))
           & (F.col("title_similarity") == F.col("book_best_title")))
links = ranked.filter(is_best).drop("work_best_title", "book_best_title").cache()
dropped = ranked.filter(~is_best).orderBy("work_key", "ebook_id").collect()

counts = links.agg(F.count(F.lit(1)).alias("pairs"),
                   F.countDistinct("work_key").alias("works"),
                   F.countDistinct("ebook_id").alias("books")).first()
logger.info("Best title (D58): %s of %s matches kept, linking %s works and %s books; %s dropped: %s",
            counts["pairs"], matches.count(), counts["works"], counts["books"], len(dropped),
            [(row["work_key"], row["ebook_id"], row["ol_title_raw"], row["pg_title_raw"],
              round(row["title_similarity"], 2), round(row["work_best_title"], 2), round(row["book_best_title"], 2))
             for row in dropped])
log_several_matches(links, "After D58: ", logger)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.5: overwrite of work_book_links (D59). The columns are selected and cast one by one, so the schema of the
# table is the one of docs/data-model.md and not whatever the session left in links.
output = links.select(F.col("work_key").cast("string").alias("work_key"),
                      F.col("ebook_id").cast("int").alias("ebook_id"),
                      F.col("score").cast("double").alias("score"),
                      F.lit(MATCH_RULE).alias("match_rule"))

# Guards before the write: an overwrite with an empty result would empty the table, and the pair is the key of the
# table, which a Delta table does not enforce.
checks = output.agg(F.count(F.lit(1)).alias("rows"),
                    F.count(F.when(F.col("work_key").isNull() | F.col("ebook_id").isNull(), 1)).alias("null_keys"),
                    F.countDistinct("work_key", "ebook_id").alias("pairs")).first()
if checks["rows"] == 0:
    raise ValueError(f"{LINKS_TABLE}: no match, the overwrite would empty the table (D59)")
if checks["null_keys"]:
    raise ValueError(f"{LINKS_TABLE}: {checks['null_keys']} rows with a null work_key or ebook_id")
if checks["pairs"] != checks["rows"]:
    raise ValueError(f"{LINKS_TABLE}: {checks['rows']} rows for {checks['pairs']} pairs, a pair is repeated")

# Version read before the write, for the comparison by time travel; None when the table does not exist yet.
existed = spark.catalog.tableExists(LINKS_TABLE)
before = DeltaTable.forName(spark, LINKS_TABLE).history(1).first()["version"] if existed else None

# The table is created empty with the schema of output when it does not exist, then its rows are replaced with
# writeTo(...).overwrite: an overwrite of the rows that keeps the table and enforces its schema, so a different
# schema makes the write fail. saveAsTable with mode("overwrite") would run CREATE OR REPLACE TABLE AS SELECT,
# which replaces the schema too.
DeltaTable.createIfNotExists(spark).tableName(LINKS_TABLE).addColumns(output.schema).execute()
output.writeTo(LINKS_TABLE).overwrite(F.lit(True))

after = DeltaTable.forName(spark, LINKS_TABLE).history(1).first()
new = spark.table(LINKS_TABLE)
logger.info("%s: %s version %s, %s rows, rule %s", LINKS_TABLE, after["operation"], after["version"], new.count(),
            MATCH_RULE)

if not existed:
    logger.info("%s: created, no previous version to compare", LINKS_TABLE)
else:
    old = spark.sql(f"SELECT * FROM {LINKS_TABLE} VERSION AS OF {before}")
    keys = ["work_key", "ebook_id"]
    added = new.join(old, keys, "left_anti")
    removed = old.join(new, keys, "left_anti")
    changed = (new.alias("n").join(old.alias("o"), keys)
               .filter(~(F.col("n.score").eqNullSafe(F.col("o.score"))
                         & F.col("n.match_rule").eqNullSafe(F.col("o.match_rule")))))
    logger.info("%s: compared with version %s (%s rows): %s pairs added, %s removed, %s with a changed score or rule; "
                "added %s, removed %s",
                LINKS_TABLE, before, old.count(), added.count(), removed.count(), changed.count(),
                [(row["work_key"], row["ebook_id"]) for row in added.orderBy(*keys).limit(10).collect()],
                [(row["work_key"], row["ebook_id"]) for row in removed.orderBy(*keys).limit(10).collect()])

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
