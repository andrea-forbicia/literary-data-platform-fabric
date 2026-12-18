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
# Draws the matches to read by hand for the precision of the linking (step 6.6, D60).
# 
# - **Input:** `dbo.work_book_links`, `dbo.ol_works`, `dbo.ol_work_authors`, `dbo.ol_authors`, `dbo.pg_books` and `dbo.pg_book_authors` of the default lakehouse, `lh_silver`. They are only read.
# - **Output:** none; the pairs to read are logged, with the source titles, the authors and their years. The verdicts are recorded in `docs/metrics.md`.
# 
# Rules of the sample:
# 
# - the matches are split on their score: below 1 (the normalised title or author differs) and 1 (both are equal);
# - every match with a score below 1 is read, and `SAMPLE_SIZE` of the others are drawn;
# - the draw takes the first pairs ordered by a hash of `SEED` and of the key: the same matches give the same sample in every session;
# - the precision is the mean of the two strata weighted by their size, not the plain share of right pairs in the sample.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import Column
from pyspark.sql import functions as F

SEED = 42
SAMPLE_SIZE = 50        # matches drawn among those with score 1 (D60)
PERFECT_SCORE = 1 - 1e-9  # the score is a sum of doubles: 1 is compared with a tolerance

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
