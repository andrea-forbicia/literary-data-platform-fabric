# Data model

**Draft (step 2.2).** Table names may get a schema or a prefix per layer (step 2.3.1). Column details are confirmed on the real data in phase 5.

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
        int first_publish_year
        int revision
        timestamp last_modified
    }
    ol_authors {
        string author_key PK
        string name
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
- **Works and authors are many-to-many**, so the relationship has its own bridge table.
- **Gutenberg has no author ID.** Authors are stored per book, identified by their position in the `Authors` field. They are not merged into a list of unique people: two spellings of one person would need a matching of their own, and the link with Open Library only needs the names of each book.
- **One work can be linked to several ebooks** (editions or split texts), so the link has a two-column key. Whether an ebook can be linked to several works is decided in step 6.4.

### Columns left out

- **Edition key** in ratings and reading log: no question needs it, and it is often missing.
- **Subjects**: they are only used to select the subset.

### Ratings and reading log have no key

The dumps have no user or event identifier, so identical rows can be different users who did the same thing on the same day. Measured on the first 1,000,000 compressed bytes of each file (dump of 2026-11-30; not a random sample):

| Dump | Rows read | Rows identical to an earlier one | Same, ignoring the edition |
| --- | --- | --- | --- |
| Ratings | 106,906 | 525 (0.5%) | 655 (0.6%) |
| Reading log | 125,885 | 4,955 (3.9%) | 9,430 (7.5%) |

The source does not tell real repetitions from errors. Removing identical rows would probably delete real readers, so they are kept.

They are stored one row per source row and fully rewritten from every dump (D3 in `docs/decisions.md`).

### How the tables are loaded

| Tables | Load | Reason |
| --- | --- | --- |
| `ol_works`, `ol_authors`, `pg_books` | MERGE on the source key | They have a unique key |
| `ol_work_authors`, `pg_book_authors` | Follow their parent record: when it changes, its rows are replaced | A MERGE on the pairs alone would keep an author removed from the source |
| `ol_ratings`, `ol_reading_log` | Full overwrite | No key, and every dump is a complete snapshot |
| `work_book_links` | Decided in phase 6 | Depends on the matching rule |
