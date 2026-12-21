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

# # nb_test_normalize
# 
# Automatic tests of `normalize_title` and `normalize_name` of `nb_silver_common`, the text rules of the linking (D51, D56, D63). Asked by the review of phase 6, written in the review of phase 8.
# 
# - **Input:** none; the cases are written in the notebook. No table is read.
# - **Output:** none. Every case is logged, and the notebook stops with an error if one result differs from the expected one.
# 
# How it works:
# 
# - each case is an input and its expected result, built by hand from the rules, not copied from a run;
# - the functions are applied to a small DataFrame of the cases, so the test runs the same Spark expressions as `nb_silver_linking`, with the regular expressions of Java;
# - results are compared with the null-safe equality, so a null expected and a null obtained are equal;
# - a known limit is tested as it is today, with a comment: `John Smith Jr.` has the surname `jr` (review of phase 6). A test that changes shows that the rule changed, on purpose or not.
# 
# Run it after every change of the text rules, before `nb_silver_linking`.

# CELL ********************

%run nb_silver_common

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from pyspark.sql import types as T

logger = get_logger("nb_test_normalize")  # defined in nb_silver_common

# (title, expected normalised title)
TITLE_CASES = [
    ("The Adventures of Tom Sawyer", "adventures of tom sawyer"),      # leading English article
    ("Anne of Green Gables", "anne of green gables"),                  # "an" only as a whole word
    ("An Old-Fashioned Girl", "old fashioned girl"),                   # article, and hyphen as a space
    ("Les Misérables", "les miserables"),                              # accent, composed form (D51)
    ("Les Mise\u0301rables", "les miserables"),                        # accent as a combining mark
    ("Æsop's Fables", "aesops fables"),                                # two letters, apostrophe removed
    ("Pride and Prejudice: A Novel", "pride and prejudice"),           # subtitle after a colon
    ("Ivanhoe; A Romance", "ivanhoe"),                                 # subtitle after a semicolon
    (": Untitled", "untitled"),                                        # only a separator before: kept whole
    ("Frankenstein, or the Modern Prometheus", "frankenstein"),        # alternative title (D56)
    ("Moby Dick, Complete", "moby dick"),                              # ", Complete" (D56)
    ("Orlando, a Novella", "orlando a novella"),                       # not a tail: "novel" is not a whole word
    ("Mansfield Park [1/3]", "mansfield park"),                        # volume in brackets (D63)
    ("War and Peace, Vol. 2 of 3", "war and peace"),                   # volume after a comma (D63)
    ("Les Misérables, Tome 1", "les miserables"),                      # French volume (D63)
    ("Volume 1", "volume 1"),                                          # a volume with no title before is kept
    ('"Volume 1"', "volume 1"),                                        # the cut leaves only quotes: kept whole
    ("Henry IV, Part 1", "henry iv part 1"),                           # parts are different works (D63)
    ("Le roman d'un jeune homme pauvre (Novel)", "le roman dun jeune homme pauvre"),  # "(Novel)" (D63)
    ("The Mark of Zorro (Play)", "mark of zorro play"),                # "(Play)" is an adaptation (D61)
    ("The Murders in the Rue Morgue, and Other Stories", "murders in the rue morgue"),  # D63
    (None, None),
]

# (name, expected normalised full name, expected surname)
NAME_CASES = [
    ("Twain, Mark", "mark twain", "twain"),                            # inverted name
    ("Mark Twain", "mark twain", "twain"),                             # name in reading order
    ("Homer", "homer", "homer"),                                       # one word
    ("Doyle, Arthur Conan", "arthur conan doyle", "doyle"),            # several given names
    ("García Márquez, Gabriel", "gabriel garcia marquez", "marquez"),  # last word of a double surname
    ("Brontë, Charlotte", "charlotte bronte", "bronte"),               # accent
    ("O'Brien, Flann", "flann obrien", "obrien"),                      # apostrophe
    ("Dickens, Charles (Charles John Huffam)", "charles dickens", "dickens"),  # text in parentheses
    ("Tolstoy, Leo, graf", "leo tolstoy", "tolstoy"),                  # text after a second comma
    ("Smith, John, Jr.", "john smith", "smith"),                       # suffix after a second comma
    ("Smith, Jr.", "smith", "smith"),                                  # suffix right after the comma
    ("John Smith Jr.", "john smith jr", "jr"),                         # known limit: suffix without a comma
    (None, None, None),
]

titles = spark.createDataFrame(TITLE_CASES, T.StructType([T.StructField("title", T.StringType()),
                                                          T.StructField("expected", T.StringType())]))
title_results = titles.select("title", "expected", normalize_title(F.col("title")).alias("result")).collect()

full_name, surname = normalize_name(F.col("name"))
names = spark.createDataFrame(NAME_CASES, T.StructType([T.StructField("name", T.StringType()),
                                                        T.StructField("expected_full", T.StringType()),
                                                        T.StructField("expected_surname", T.StringType())]))
name_results = names.select("name", "expected_full", "expected_surname",
                            full_name.alias("full"), surname.alias("surname")).collect()

failures = []
for row in title_results:
    ok = row["result"] == row["expected"]  # None == None is True: same as the null-safe equality
    logger.log(logging.INFO if ok else logging.ERROR, "title %r -> %r%s", row["title"], row["result"],
               "" if ok else f", expected {row['expected']!r}")
    if not ok:
        failures.append(f"title {row['title']!r}")
for row in name_results:
    ok = row["full"] == row["expected_full"] and row["surname"] == row["expected_surname"]
    logger.log(logging.INFO if ok else logging.ERROR, "name %r -> %r, %r%s", row["name"], row["full"], row["surname"],
               "" if ok else f", expected {row['expected_full']!r}, {row['expected_surname']!r}")
    if not ok:
        failures.append(f"name {row['name']!r}")

if failures:
    raise AssertionError(f"{len(failures)} of {len(title_results) + len(name_results)} cases failed: "
                         + "; ".join(failures))
logger.info("All %s title cases and %s name cases passed", len(title_results), len(name_results))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
