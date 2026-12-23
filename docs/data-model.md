# Data model

Design of step 2.2. Each layer has its own item (D5, D6), so table names have no layer prefix. Column details are confirmed on the real data in phase 5.

## Silver

```mermaid
erDiagram
    ol_works ||--o{ ol_work_authors : "has"
    ol_authors ||--o{ ol_work_authors : "writes"
    ol_works ||--o{ ol_ratings : "receives"
    ol_works ||--o{ ol_reading_log : "receives"
    ol_works ||--o{ work_book_links : "matched to"
    pg_books ||--o{ work_book_links : "matched to"
    pg_books ||--o{ pg_book_authors : "has"

    ol_works {
        string work_key PK
        string title
        string first_publish_date
        int first_publish_year
        int revision
        timestamp last_modified
    }
    ol_authors {
        string author_key PK
        string name
        string birth_date
        string death_date
        int birth_year
        int death_year
        int revision
        timestamp last_modified
    }
    ol_work_authors {
        string work_key PK, FK
        string author_key PK, FK
    }
    ol_ratings {
        string work_key FK
        int rating
        date rating_date
    }
    ol_reading_log {
        string work_key FK
        string shelf
        date log_date
    }
    pg_books {
        int ebook_id PK
        string title
        string language
        date issued
    }
    pg_book_authors {
        int ebook_id PK, FK
        int author_position PK
        string name
        string role
        string life_dates
        int birth_year
        int death_year
    }
    work_book_links {
        string work_key PK, FK
        int ebook_id PK, FK
        double score
        string match_rule
    }
```

### Keys and relationships

- **Keys are those of the sources** (`/works/OL...W`, `/authors/OL...A`, the ebook ID). Surrogate keys are only created in gold. A Delta table in the lakehouse does not enforce primary keys: uniqueness comes from the load and is verified by the checks of phase 8.
- **Works and authors are many-to-many**, so the relationship has its own bridge table. `ol_work_authors` has one row per pair named by a work: entries without a key are dropped, a pair named twice gives one row, and an author key not found in `ol_authors` is kept (D35), so a join with `ol_authors` must be a left join.
- **Gutenberg has no author ID.** Authors are stored per book, identified by their position in the `Authors` field. They are not merged into a list of unique people: two spellings of one person would need a matching of their own, and the link with Open Library only needs the names of each book.
- **`pg_book_authors` holds every contributor of the `Authors` field**, not only the authors: `role` holds the role written in square brackets by the source (Illustrator, Translator, Editor and others) and is null for an author. Who counts as an author is decided where it is used, in the matching of phase 6 and in gold (D26).
- **Life dates keep their source text** in `life_dates` (for example `1842-1914?`, `active 1909-1917`). `birth_year` and `death_year` hold every year the source states as a birth or a death, uncertain ones included, with years before the common era as negative numbers; a period of activity or a century gives no year (D27).
- **Open Library dates keep their source text** in `first_publish_date`, `birth_date` and `death_date`. The year columns take the first year of 3 or 4 digits in the text, uncertain ones included, negative before the common era; a period of activity, a century or a year after the snapshot gives no year (D34). It is the rule of the Gutenberg life dates (D27).
- **One work can be linked to several ebooks** (editions or split texts), so the link has a two-column key. Among several matches, only the best title of each work and of each ebook is kept, ties included (D58): a work keeps its volumes and duplicate ebooks, and an ebook can be linked to several works only when their titles are equally similar, which happens once on the 5% sample (ebook 344, "The Merry Men", held twice by Open Library).

### Columns left out

- **Edition key** in ratings and reading log: no question needs it, and it is often missing.
- **Subjects**: they are only used to select the subset.

### Ratings and reading log have no key

The dumps have no user or event identifier, so identical rows can be different users who did the same thing on the same day. Measured on the first 1,000,000 compressed bytes of each file (dump of 2026-11-30; not a random sample):

| Dump | Rows read | Rows identical to an earlier one | Same, ignoring the edition |
| --- | --- | --- | --- |
| Ratings | 106,906 | 525 (0.5%) | 655 (0.6%) |
| Reading log | 125,885 | 4,955 (3.9%) | 9,430 (7.5%) |

Events whose work is missing from the works dump are kept, for the "Unknown" work of gold; rows with an invalid rating, shelf or date are discarded and counted (D36). The source does not tell real repetitions from errors. Removing identical rows would probably delete real readers, so they are kept.

They are stored one row per source row and fully rewritten from every dump (D3 in `docs/decisions.md`).

### How the tables are loaded

| Tables | Load | Reason |
| --- | --- | --- |
| `ol_works`, `ol_authors`, `pg_books` | MERGE on the source key, deleting the rows no longer in the source (D42) | They have a unique key |
| `ol_work_authors`, `pg_book_authors` | MERGE on the full key, deleting the rows no longer in the source (D39) | A MERGE that only inserts would keep an author removed from the source |
| `ol_ratings`, `ol_reading_log` | Full overwrite | No key, and every dump is a complete snapshot |
| `work_book_links` | Full overwrite, stopped by an empty result, a null key or a repeated pair (D59) | Derived in full at every run from silver and the matching rules |

### Staging tables

The schema `staging` of `lh_silver` holds a Delta copy of the Open Library dumps, written in step 5.2.1 (D28). Gzip files cannot be split, so Spark reads each one with a single task: the copy is read in parallel by the later steps instead of decompressing the dumps again. The rows are those of the source, with the JSON still as text.

The copy is written by `nb_staging_openlibrary`, once per snapshot, and every row carries the date of its snapshot in the column `snapshot` (D33). `nb_silver_openlibrary` reads it and stops if the tables do not all come from one snapshot.

`staging.ol_rejected` holds the records of works and authors that `nb_silver_openlibrary` cannot read: missing JSON, invalid JSON, JSON that does not fit the schema, missing key, or a key different from the key column of the dump. Each row keeps the fields of the dump as text, the dump, the reason and the snapshot, and the table is rewritten at every run (D32).

These tables are not clean data: they are not part of the model above, and they stay out of the semantic model and of gold. The clean tables are in the schema `dbo`.

## Gold

```mermaid
erDiagram
    dim_work ||--o{ fact_rating : "rated in"
    dim_date ||--o{ fact_rating : "on"
    dim_work ||--o{ fact_reading_log : "logged in"
    dim_date ||--o{ fact_reading_log : "on"
    dim_work ||--o{ bridge_work_author : "has"
    dim_author ||--o{ bridge_work_author : "writes"
    dim_work ||--o{ work_book_link : "matched in"

    dim_work {
        bigint work_sk PK
        string work_key
        string title
        int first_publish_year
        int first_publish_decade
        bit is_on_gutenberg
    }
    dim_author {
        bigint author_sk PK
        string author_key
        string name
        int birth_year
        int death_year
    }
    bridge_work_author {
        bigint work_sk PK, FK
        bigint author_sk PK, FK
    }
    dim_date {
        int date_sk PK
        date full_date
        int year
        int month
    }
    fact_rating {
        bigint work_sk FK
        int date_sk FK
        int rating
    }
    fact_reading_log {
        bigint work_sk FK
        int date_sk FK
        string shelf
    }
    work_book_link {
        bigint work_sk FK
        int ebook_id
        float score
        string match_rule
    }
```

Beside the star schema, gold holds two tables for the quality page of the report (D98): `work_book_link`, one row per pair matched in phase 6 with the surrogate key of its work, and `check_result`, the results of the last run of the checks (the columns of `lh_silver.quality.check_results`, see Quality checks), which has no relationship.

### Grain

| Fact table | One row is | Measures |
| --- | --- | --- |
| `fact_rating` | One rating given to a work on a day | Number of ratings, average rating |
| `fact_reading_log` | One entry of a work on a shelf on a day | Number of entries (factless: rows are counted) |

The grain is the single event, not a daily count (D4 in `docs/decisions.md`). The fact tables have no unique key: the check is that they have as many rows as silver.

### How the questions are answered

| # | Tables | Attention to |
| --- | --- | --- |
| Q1 | `fact_reading_log`, `dim_work`, bridge, `dim_author` | Only the `Already Read` shelf. A work with two authors counts for both, but once in the total |
| Q2 | `fact_rating`, `dim_work` | The decade is that of publication, not of the rating |
| Q3 | `dim_work`, `fact_reading_log` | Start from `dim_work`: works never read count as zero, otherwise median and average are too high |
| Q4 | `dim_work`, bridge, `dim_author` | No fact table needed: works are counted |

### How the tables are loaded

`usp_load_gold` loads everything in one transaction (D64, D67): if a step fails, gold goes back to the last good load.

| Tables | Load | Reason |
| --- | --- | --- |
| `dim_work`, `dim_author` | MERGE on the source key, deleting the rows no longer in silver, except the "Unknown" row (D65 to D67) | The surrogate keys must not change between runs |
| `dim_date` | Insert of the missing days, for the whole years of the events (D68) | A date never changes |
| `bridge_work_author`, `fact_rating`, `fact_reading_log` | Emptied and reloaded from silver | The events have no key, and silver always holds all of them |
| `work_book_link`, `check_result` | Emptied and reloaded from silver: all the pairs, and the results of the last run of the checks (D98) | Silver rewrites the pairs at every run (D59), and only the last run is shown |

The views `vw_q1_...` to `vw_q4_...` hold the answers to the questions in SQL (D69).

### Works with several authors

A join between a fact table and the bridge gives one row per event and author, so the events of a work with two authors appear twice. Every row is right, their sum is not (measured in `docs/metrics.md`). Three rules:

1. **Totals** read the fact table only, without the bridge.
2. **Rankings by author** join the bridge: a work counts for each of its authors, and the rows are never added up.
3. **Filters on the author** use `EXISTS`, not a join, so an event is counted once even if two authors of its work pass the filter.

A weight in the bridge (for example 0.5 for each of two authors) would make the sums right, but the number of an author would no longer say how much their works are read, which is what Q1 asks.

### Column types

Confirmed in step 7.1 on the 5% sample (`docs/metrics.md`): tables, keys and relationships of the draft hold, with no change. The lengths are in bytes, not characters, and leave a margin over the longest value of the sample, because the full load will bring longer ones. Measured again in step 11.1 on the full subset: every value fits. A longer value stops the load with an error, it is not cut.

| Columns | Type | Longest value in the sample | In the full subset |
| --- | --- | --- | --- |
| `work_key`, `author_key` | `VARCHAR(50) NOT NULL` | 18 and 20 | 18 and 20 |
| `title` | `VARCHAR(2000)`, can be null | 216 | 505 |
| `name` | `VARCHAR(500)`, can be null | 48 | 81 |
| `shelf` | `VARCHAR(50) NOT NULL` | 17 (`Currently Reading`) | 17 |
| Years | `INT`, can be null: 103 of 475 authors have no birth year, and the "Unknown" work has no year | - | - |

The sample has no event without a work and no pair without an author, so nothing points to the "Unknown" rows yet: they stay as a guard (D35, D36). The "Unknown" work is not a work: the queries that count works from `dim_work` (Q3, Q4) must leave it out. The "Unknown" author is not a person: the views by author (Q1, Q4) keep its row, so no work or entry is lost, and a ranking of the authors filters it out (`author_key <> 'UNKNOWN'`).

### Choices

- **Two fact tables, not one.** Ratings and reading log are different events with different measures. They share `dim_work` and `dim_date` (conformed dimensions), so they can be compared without joining the facts to each other, which would multiply the rows.
- **Surrogate keys** keep gold independent from the source keys, allow an "unknown" row and make SCD type 2 possible (steps 7.2-7.4).
- **The author is not in the fact tables.** An event concerns a work: one row per author would count it several times. The bridge keeps the relationship (step 7.6).
- **Every work has at least one row in the bridge.** A work without an author, or whose author is missing, is linked to the "Unknown" author, and the "Unknown" work too: a query by author never loses works or events.
- **`is_on_gutenberg` is an attribute of the work**, computed from the links in silver. The single ebooks are not in gold because no question needs them.
- **`shelf` stays in the fact table** (degenerate dimension): it has four values and no other attribute.
- **`dim_date` describes the day of the event.** The publication year is an attribute of the work, because only the year is known.

## Semantic model and report

`sm_literary` is a Direct Lake model on `wh_gold` (D92). It holds the 6 tables of the star schema and the two quality tables (D94, D98), not the views. `rpt_literary` reads only this model (D99).

### Relationships

All are many-to-one, from the table on the left to the one on the right.

| From | To | Filter direction |
| --- | --- | --- |
| `fact_rating[work_sk]`, `fact_reading_log[work_sk]`, `work_book_link[work_sk]` | `dim_work[work_sk]` | One: the dimension filters the table |
| `fact_rating[date_sk]`, `fact_reading_log[date_sk]` | `dim_date[date_sk]` | One |
| `bridge_work_author[author_sk]` | `dim_author[author_sk]` | One |
| `bridge_work_author[work_sk]` | `dim_work[work_sk]` | Both, so that a filter on the author reaches the facts (D95) |

`check_result` has no relationship.

### Measures

The definitions are in `fabric/report/sm_literary.SemanticModel/definition/tables/`; a measure lives in the table it counts.

| Measure | Table | What it calculates | Attention to |
| --- | --- | --- | --- |
| `Read entries` | `fact_reading_log` | Entries on the "Already Read" shelf (Q1) | The other shelves are never added |
| `Works read` | `fact_reading_log` | Distinct works with at least one "Already Read" entry | Not used in the report |
| `Average reads per work` | `fact_reading_log` | Average of `Read entries` over the works (Q3) | Goes through `dim_work`, so a work never read counts as 0; leaves out the "Unknown" work |
| `Median reads per work` | `fact_reading_log` | Median of the same values (Q3) | As above. Not moved by a few very popular works |
| `Ratings` | `fact_rating` | Number of ratings (Q2) | Always shown beside the average |
| `Rated works` | `fact_rating` | Distinct works with at least one rating | Not used in the report |
| `Average rating` | `fact_rating` | Average of the single ratings (Q2) | A work with many ratings weighs more |
| `Works` | `dim_work` | Number of works | Leaves out the "Unknown" work |
| `Works on Gutenberg` | `dim_work` | Works linked to at least one ebook (Q4) | 0, not blank, when there are works but none is linked |
| `Share on Gutenberg` | `dim_work` | `Works on Gutenberg` / `Works` (Q4) | `DIVIDE` returns blank instead of an error when there are no works |
| `Checks` | `check_result` | Results of the checks of the last successful load | A run stopped by a blocking check never reaches gold (D98) |
| `Checks passed`, `Checks not passed` | `check_result` | The same, by status | "Not passed" includes the warnings. 0, not blank, when no check has that status |
| `Last check run` | `check_result` | Time of the last check | UTC |
| `Matched pairs` | `work_book_link` | Pairs of a work and an ebook | More than `Works on Gutenberg`: a work can have several ebooks |
| `Average match score` | `work_book_link` | Average score of the pairs | Score of the accepted pairs, not the precision of the matching |

### Pages of the report

| Page | Question | Visuals | Filters set in the report |
| --- | --- | --- | --- |
| Most read | Q1 | Top 10 works, top 10 authors, total of the entries, slicer on the decade | Top 10 by `Read entries` (ties are kept); the "Unknown" author is left out |
| By decade | Q2, Q4 | Number of ratings (columns) with the average (line); share of works on Gutenberg | - |
| Gutenberg | Q3, Q4 | Average and median reads per work by availability; share of the works, in total and by author | The "Unknown" work is left out of the chart |
| Data quality | - | Results of the checks of the last load; matched pairs; precision and recall | - |

- Authors are grouped by name, not by key (D100).
- The axis of the decades is categorical and sorted by decade: the default continuous axis named one decade out of two and showed 1940, which is not in the data. A decade with no data has no gap on the axis.
- Precision and recall on the page Data quality are text written by hand, from the reading of phase 6 (D98): they do not change with a new load.
- The numbers were compared with the views of Q1-Q4 in step 10.4 (`docs/metrics.md`).

Screenshots of the development workspace, 5% sample, 2026-12-23. The portal was in Italian: `Vero` and `Falso` are true and false, and the decimal separator is a comma.

**Most read**

![Most read: top works and authors, total of the entries, slicer on the decade](images/report-most-read.png)

**By decade**

![By decade: ratings and average rating, share of works on Gutenberg](images/report-by-decade.png)

**Gutenberg**

![Gutenberg: reads per work by availability, share of works by author](images/report-gutenberg.png)

**Data quality**

![Data quality: results of the checks, matched pairs, precision and recall](images/report-data-quality.png)

## Quality checks

`nb_quality_silver` checks the silver tables before gold is loaded (phase 8, D71 to D78). The pipeline `pl_load_gold` runs it and loads gold only when it succeeds (D79).

### Log tables

Both are in the schema `quality` of `lh_silver` (D74), and are only appended to: every run adds its own rows, with a new `run_id`.

| Table | One row per | Columns |
| --- | --- | --- |
| `quality.check_results` | check and run | `run_id`, `checked_at` (UTC), `check_name`, `table_name`, `severity` (`blocking` or `warning`), `status` (`passed`, `failed` or `error`), `wrong_rows`, `error` |
| `quality.row_counts` | table and run | `run_id`, `checked_at`, `table_name`, `row_count` |

`wrong_rows` is the number of wrong rows, except in the change of rows (difference in rows from the last good run) and in the freshness (days over the limit). A check whose query fails has the status `error` and stops the run whatever its severity.

### Severity

The severity follows the cause (D73). **Blocking**: only an error of ours can produce it, or gold would be wrong: the notebook fails and gold keeps the last good data. **Warning**: the source can legitimately do it: it is logged and the run goes on.

### The checks

44 results per run: 34 checks of the list `CHECKS`, one change of rows for each of the 8 tables, and the freshness of the 2 sources. The 8 tables are `ol_works`, `ol_authors`, `ol_work_authors`, `ol_ratings`, `ol_reading_log`, `pg_books`, `pg_book_authors` and `work_book_links`.

| Check | Tables | Severity | Reason | Step, decision |
| --- | --- | --- | --- | --- |
| `<table>_not_empty` | the 8 tables | blocking | An empty table passes every check on single rows | 8.4, D77 |
| `<table>_key_not_null` | the 6 tables with a key | blocking | A null key cannot be joined, and the MERGE of silver would never update its row | 8.2, D73 |
| `<table>_key_unique` | the 6 tables with a key | blocking | A repeated key multiplies the rows of every join, and the totals of the report | 8.2, D73 |
| `ol_ratings_in_ol_works`, `ol_reading_log_in_ol_works` | events | blocking | Silver keeps only the events of the works of the subset (D37), so an event without its work comes from a load stopped halfway, not from the source | 8.2, D73 |
| `ol_work_authors_in_ol_authors` | `ol_work_authors` | warning | Open Library can list an author record that does not exist (D35) | 8.2, D73 |
| `ol_work_authors_in_ol_works`, `pg_book_authors_in_pg_books`, `work_book_links_in_ol_works`, `work_book_links_in_pg_books` | bridges and links | blocking | Our code writes them from the tables they point to, so a row whose work or book is gone comes from a run stopped halfway or a notebook not run again; a stale link would mark a work as on Gutenberg | review of phase 8, D73 |
| `ol_ratings_rating_valid` | `ol_ratings` | blocking | Ratings are from 1 to 5, and `nb_silver_openlibrary` already leaves out every other value | 8.3, D75 |
| `ol_reading_log_shelf_valid` | `ol_reading_log` | blocking | The four shelves of the source; another value is an error of the parsing | 8.3, D75 |
| `ol_works_year_in_subset` | `ol_works` | blocking | Works outside the years of the subset in `vl_literary` mean a wrong filter | 8.3, D75 |
| `ol_authors_life_possible`, `pg_book_authors_life_possible` | authors of both sources | warning | Death before birth, or a life over 120 years: errors of the source, which the report can show as they are | 8.3, D75 |
| `ol_work_authors_born_before_work` | `ol_work_authors` | warning | An author born in the year of the work or later; D70 looks only at the oldest author with a known year | 8.3, D75 |
| `pg_books_language_format` | `pg_books` | warning | Codes of 2 or 3 lower case letters separated by `; `; only the format is checked | 8.3, D75 |
| `<table>_row_change` | the 8 tables | warning over 10%, blocking over 50% | Rows lost or loaded twice, compared with the last run without a blocking failure. The parameter `accept_row_changes` turns blocking into warning for one run | 8.4, D76, D77 |
| `<source>_freshness` | `ol_works`, `pg_books` | warning | Snapshot older than 45 days (Open Library) or 90 days (Gutenberg): old data are still right | 8.4, D78 |

### Second line in gold

The procedures of `wh_gold` do not rely on the checks: each one stops with an error from 50001 to 50009 when the silver table it reads is empty, and `usp_load_gold` rolls back the whole load (D67). This also protects gold when the procedure is run outside the pipeline.
