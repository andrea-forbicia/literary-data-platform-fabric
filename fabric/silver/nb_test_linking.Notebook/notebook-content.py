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

# # nb_test_linking
# 
# Draws the matches to read by hand for the precision of the linking (step 6.6, D60) and the works without a match to read for its recall (step 6.7, D62).
# 
# - **Input:** `dbo.work_book_links`, `dbo.ol_works`, `dbo.ol_work_authors`, `dbo.ol_authors`, `dbo.pg_books` and `dbo.pg_book_authors` of the default lakehouse, `lh_silver`. They are only read.
# - **Output:** none; the pairs and the works to read are logged, with the source titles, the authors and their years. The verdicts are recorded in `docs/metrics.md`.
# 
# Rules of the precision sample:
# 
# - the matches are split on their score: below 1 (the normalised title or author differs) and 1 (both are equal);
# - every match with a score below 1 is read, and `SAMPLE_SIZE` of the others are drawn;
# - the draw takes the first pairs ordered by a hash of a seed and of the key: the same matches give the same sample in every session;
# - the precision is the mean of the two strata weighted by their size, not the plain share of right pairs in the sample.
# 
# Rules of the recall sample:
# 
# - the works without a match are split on the best title similarity among their candidates of the blocking (D52): at least `SIMILAR_TITLE`, no candidate at all, or lower;
# - every work of the first two groups is read, and `SAMPLE_SIZE` of the third are drawn, with the same hash;
# - the books shown next to a work do not come from the blocking, which may be what lost the match: they are the most similar titles of the whole catalogue, whoever the author is (`T`), and the closest books of any contributor with the same surname (`A`), first those whose full title contains the title of the work or the opposite. A book published under a completely different title can still be missed.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import Column, Window
from pyspark.sql import functions as F

SEED = 42               # precision sample of step 6.6 (D60)
RECALL_SEED = 43        # 42 for the first measure; a new draw after the new title rules (D63)
SAMPLE_SIZE = 50        # matches drawn among those with score 1 (D60)
PERFECT_SCORE = 1 - 1e-9  # the score is a sum of doubles: 1 is compared with a tolerance
SIMILAR_TITLE = 0.5     # works without a match with a candidate title at least this similar are all read (D62)
CATALOGUE_TITLE = 0.6   # a book by another surname is shown only with a title at least this similar
BOOKS_BY_TITLE = 2      # books shown per work, most similar titles of the whole catalogue
BOOKS_BY_AUTHOR = 3     # books shown per work, same surname
TITLE_LENGTH = 110      # characters of a Gutenberg title shown in the log

logger = get_logger("nb_test_linking")  # defined in nb_silver_common


def one_line(text: Column) -> Column:
    """Text on a single line: some Gutenberg titles hold line breaks."""
    return F.regexp_replace(text, r"\s+", " ")


def person() -> Column:
    """Author with the years, for example "Doyle, Arthur Conan (1859-1930)"; ? for a missing name or year."""
    return F.concat(F.coalesce(one_line(F.col("name")), F.lit("?")), F.lit(" ("),
                    F.coalesce(F.col("birth_year").cast("string"), F.lit("?")), F.lit("-"),
                    F.coalesce(F.col("death_year").cast("string"), F.lit("?")), F.lit(")"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Sample of step 6.6. The hash does not depend on the partitions, unlike rand(seed); the key breaks the ties.
links = (spark.table("dbo.work_book_links")
         .withColumn("perfect", F.col("score") >= PERFECT_SCORE)
         .withColumn("draw", F.xxhash64(F.lit(SEED), F.col("work_key"), F.col("ebook_id")))
         .cache())
imperfect = links.filter(~F.col("perfect"))
drawn = links.filter("perfect").orderBy("draw", "work_key", "ebook_id").limit(SAMPLE_SIZE)
sample = imperfect.unionByName(drawn)

# One text per work and per book, with every author. Only the Gutenberg entries without a role are authors (D50).
ol_people = (spark.table("dbo.ol_work_authors")
             .join(spark.table("dbo.ol_authors"), "author_key", "left")
             .groupBy("work_key")
             .agg(F.concat_ws("; ", F.sort_array(F.collect_list(person()))).alias("ol_authors")))
pg_people = (spark.table("dbo.pg_book_authors").filter(F.col("role").isNull())
             .groupBy("ebook_id")
             .agg(F.concat_ws("; ", F.sort_array(F.collect_list(person()))).alias("pg_authors")))

# Left joins: a match without its work or its book would be an error, and must be seen instead of disappearing.
to_read = (sample
           .join(spark.table("dbo.ol_works").select("work_key", one_line(F.col("title")).alias("ol_title"),
                                                    "first_publish_year"), "work_key", "left")
           .join(spark.table("dbo.pg_books").select("ebook_id", one_line(F.col("title")).alias("pg_title"),
                                                    "language"), "ebook_id", "left")
           .join(ol_people, "work_key", "left")
           .join(pg_people, "ebook_id", "left")
           .orderBy("perfect", "score", "work_key", "ebook_id")
           .collect())

total, below = links.count(), imperfect.count()
logger.info("Matches: %s, %s with a score below 1 (all read), %s with score 1 (%s drawn, seed %s); %s pairs to read",
            total, below, total - below, len(to_read) - below, SEED, len(to_read))

lines = [f"{number} | {row['score']:.3f} | {row['work_key']} | {row['ebook_id']} | "
         f"OL: {row['ol_title']} [{row['first_publish_year']}] {row['ol_authors']} | "
         f"PG: {row['pg_title']} [{row['language']}] {row['pg_authors']}"
         for number, row in enumerate(to_read, start=1)]
logger.info("Pairs to read, number | score | work | ebook | Open Library | Gutenberg:\n%s", "\n".join(lines))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Step 6.7: works without a match, with their group (D62). The candidates are those of the blocking of
# nb_silver_linking: same Soundex code of a surname, only the Gutenberg entries without a role (D50, D52).
unmatched = (spark.table("dbo.ol_works").join(links.select("work_key").distinct(), "work_key", "left_anti")
             .select("work_key", one_line(F.col("title")).alias("ol_title"), "first_publish_year",
                     normalize_title(F.col("title")).alias("ol_norm"), normalize(F.col("title")).alias("ol_full"))
             .cache())
books = (spark.table("dbo.pg_books")
         .select("ebook_id", one_line(F.col("title")).alias("pg_title"), "language",
                 normalize_title(F.col("title")).alias("pg_norm"), normalize(F.col("title")).alias("pg_full"))
         .cache())

ol_surnames = (spark.table("dbo.ol_work_authors").join(spark.table("dbo.ol_authors"), "author_key")
               .select("work_key", normalize_name(F.col("name"))[1].alias("surname"))
               .filter(F.col("surname").isNotNull()).distinct())
pg_surnames = (spark.table("dbo.pg_book_authors")
               .select("ebook_id", F.col("role").isNull().alias("is_author"),
                       normalize_name(F.col("name"))[1].alias("surname"))
               .filter(F.col("surname").isNotNull()).distinct().cache())

candidates = (unmatched.select("work_key", "ol_norm").join(ol_surnames, "work_key")
              .withColumn("block_key", F.soundex("surname"))
              .join(pg_surnames.filter("is_author").select("ebook_id", F.soundex("surname").alias("block_key")),
                    "block_key")
              .select("work_key", "ol_norm", "ebook_id").distinct()
              .join(books.select("ebook_id", "pg_norm"), "ebook_id"))
best_titles = (candidates.groupBy("work_key")
               .agg(F.max(similarity(F.col("pg_norm"), F.col("ol_norm"))).alias("best_title")))

grouped = (unmatched.join(best_titles, "work_key", "left")
           .withColumn("stratum", F.when(F.col("best_title").isNull(), "2 no candidate")
                       .when(F.col("best_title") >= SIMILAR_TITLE, "1 similar title").otherwise("3 other title"))
           .withColumn("draw", F.xxhash64(F.lit(RECALL_SEED), F.col("work_key")))
           .cache())
sizes = {row["stratum"]: row["count"] for row in grouped.groupBy("stratum").count().collect()}
works = (grouped.filter(~F.col("stratum").startswith("3"))
         .unionByName(grouped.filter(F.col("stratum").startswith("3")).orderBy("draw", "work_key").limit(SAMPLE_SIZE))
         .cache())
logger.info("Works: %s, %s linked, %s without a match, per group %s; %s to read (groups 1 and 2 whole, %s drawn from "
            "group 3, seed %s)", spark.table("dbo.ol_works").count(), links.select("work_key").distinct().count(),
            unmatched.count(), sorted(sizes.items()), works.count(), SAMPLE_SIZE, RECALL_SEED)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

def contains_words(text: Column, words: Column) -> Column:
    """True when text contains words as whole words; both are normalised texts. False when one is null."""
    return F.coalesce(F.concat(F.lit(" "), text, F.lit(" "))
                      .contains(F.concat(F.lit(" "), words, F.lit(" "))), F.lit(False))


# T: the most similar titles of the whole catalogue. No block here: about 100 works times every book.
title_rank = Window.partitionBy("work_key").orderBy(F.desc("title_similarity"), "ebook_id")
by_title = (F.broadcast(works.select("work_key", "ol_norm")).crossJoin(books.select("ebook_id", "pg_norm"))
            .withColumn("title_similarity", similarity(F.col("pg_norm"), F.col("ol_norm")))
            .filter(F.col("title_similarity") >= CATALOGUE_TITLE)
            .withColumn("position", F.row_number().over(title_rank))
            .filter(F.col("position") <= BOOKS_BY_TITLE)
            .select("work_key", "ebook_id", "title_similarity", F.lit("T").alias("found_by")))

# A: the books of any contributor with the same surname, whatever the role. The full titles, subtitle included, are
# searched one in the other: an alternative title after "; or," is cut by normalize_title.
author_rank = Window.partitionBy("work_key").orderBy(F.desc("contained"), F.desc("title_similarity"), "ebook_id")
by_author = (works.select("work_key", "ol_norm", "ol_full").join(ol_surnames, "work_key")
             .join(pg_surnames.select("ebook_id", "surname"), "surname")
             .select("work_key", "ol_norm", "ol_full", "ebook_id").distinct()
             .join(books.select("ebook_id", "pg_norm", "pg_full"), "ebook_id")
             .withColumn("title_similarity", similarity(F.col("pg_norm"), F.col("ol_norm")))
             .withColumn("contained", contains_words(F.col("pg_full"), F.col("ol_norm"))
                         | contains_words(F.col("ol_full"), F.col("pg_norm")))
             .withColumn("position", F.row_number().over(author_rank))
             .filter(F.col("position") <= BOOKS_BY_AUTHOR)
             .select("work_key", "ebook_id", "title_similarity", F.lit("A").alias("found_by")))

# Every contributor of the book, with the role when there is one.
pg_contributors = (spark.table("dbo.pg_book_authors").groupBy("ebook_id")
                   .agg(F.concat_ws("; ", F.sort_array(F.collect_list(
                       F.concat(person(), F.coalesce(F.concat(F.lit(" ["), F.col("role"), F.lit("]")), F.lit(""))))))
                        .alias("contributors")))
shown = (by_title.unionByName(by_author)
         .groupBy("work_key", "ebook_id")
         .agg(F.max("title_similarity").alias("title_similarity"),
              F.concat_ws("", F.sort_array(F.collect_set("found_by"))).alias("found_by"))
         .join(books.select("ebook_id", "pg_title", "language"), "ebook_id")
         .join(pg_contributors, "ebook_id", "left")
         .orderBy("work_key", F.desc("title_similarity"), "ebook_id")
         .collect())
found = {}
for row in shown:
    found.setdefault(row["work_key"], []).append(
        f"    {row['found_by']} {row['title_similarity'] or 0:.2f} {row['ebook_id']} "
        f"{(row['pg_title'] or '?')[:TITLE_LENGTH]} [{row['language']}] {row['contributors']}")

to_check = works.join(ol_people, "work_key", "left").orderBy("stratum", "work_key").collect()
number = 0
for stratum in sorted(sizes):
    lines = []
    for row in (row for row in to_check if row["stratum"] == stratum):
        number += 1
        lines.append(f"{number} | {row['work_key']} | {row['ol_title']} [{row['first_publish_year']}] "
                     f"{row['ol_authors']}")
        lines.extend(found.get(row["work_key"], ["    no book to show"]))
    logger.info("Works to read, group %s (%s works in the group):\n%s", stratum, sizes[stratum], "\n".join(lines))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
