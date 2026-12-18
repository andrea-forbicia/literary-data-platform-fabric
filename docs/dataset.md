# Dataset

Sources of the project: what is used, formats, access rules and subset. Some facts about Project Gutenberg were first verified in [`literary-data-platform`](https://github.com/andrea-forbicia/literary-data-platform/blob/main/docs/dataset.md), the open source project this one started from.

## Subset

Fiction first published between 1800 and 1930, selected on the Open Library works (D2 in `docs/decisions.md`).

| Source | Rule |
| --- | --- |
| Open Library works | Year from `first_publish_date` between 1800 and 1930, and at least one fiction subject |
| Open Library authors | Only the authors of the selected works |
| Ratings and reading log | Only the entries of the selected works |
| Project Gutenberg | `Type` is `Text`. No filter on language, period or genre: a book enters the analysis when it is linked to a selected work |

- **Impossible years are left out**: a work whose year is not after the birth of any of its authors has a wrong date in the source (D70). Wrong but possible years stay.
- **Language is not controlled**: the subset also contains works that are not in English.
- **Works without a year or without subjects are excluded.** They are counted in phase 5. If too many are lost, the editions dump (extension E.1) is the way to recover them. Measured in step 5.2.6 on the 1% sample: 89% of the works with a fiction-like subject have no year; D2 was reviewed and kept.
- The exact rule for "fiction subject" is written in phase 5 on the real values. It must not catch `Nonfiction`.

## Project Gutenberg

### What we use

Only the catalogue, `pg_catalog.csv.gz`, from the PGLAF mirror: `https://gutenberg.pglaf.org/cache/epub/feeds/`.

| Property | Value | Verified |
| --- | --- | --- |
| Compressed size | 5,602,458 bytes | HTTP headers, 2026-12-14 |
| Uncompressed size | 21,290,329 bytes | HTTP headers, 2026-12-14 |
| `Last-Modified` | 2026-11-08 22:43:51 GMT | HTTP headers, 2026-12-14 |
| Records | 79,769 | Open source version, snapshot of 2026-12-08 |

Size and `Last-Modified` are the same as in the snapshot of 2026-12-08 measured by the open source version, so the file has most likely not changed. The SHA-256 confirms it when the file is downloaded in phase 4.

The book texts are not downloaded.

### Columns

| Column | Content | Use |
| --- | --- | --- |
| `Text#` | Ebook ID, unique | Key |
| `Type` | Text, Sound, Dataset, Image and others (7 values) | Filter: `Text` only |
| `Issued` | Date the book entered Project Gutenberg | Not the publication year |
| `Title` | Title, with a line break in 10,943 records | Matching with Open Library |
| `Language` | One or more language codes | Descriptive, not a filter |
| `Authors` | Free text with life dates, for example `Jefferson, Thomas, 1743-1826`; empty in 165 records | Matching with Open Library |
| `Subjects`, `LoCC`, `Bookshelves` | Subjects, Library of Congress class, shelves | Descriptive, not a filter |

`Authors`, `Subjects`, `LoCC` and `Bookshelves` hold several values separated by `"; "`.

### Consequences for the project

- **Quoted fields contain line breaks**, so the file has 91,015 physical lines for 79,769 records. It must be read as multi-line CSV, never line by line.
- **There is no publication year.** The 1800-1930 period cannot be applied to this source directly: it is taken from the linked Open Library work.
- **There is no author ID.** Authors are identified by name and life dates.
- **The same title can appear several times**, as different editions or split into parts. The matching must allow several ebooks for one work.
- **The mirror only serves the current catalogue.** Past snapshots cannot be downloaded, so the incremental load cannot be tested with old Gutenberg files.

### Access rules and licence

- Catalogue files from a mirror are an allowed route; automated access to the pages of `www.gutenberg.org` is not. Read by the open source version on 2026-12-08.
- The CSV is declared as updated weekly, but on 2026-12-14 it was more than a month old. The pipeline must treat an unchanged file as normal, not as an error.
- **`www.gutenberg.org` is blocked in Italy at DNS level**, following a court order of 2020. On 2026-12-14 the name resolved to an address of the internet provider, through a rule named `inibizioni.rpz`. The project does not bypass the block and does not need the site: the PGLAF mirror is a different host and answers normally.
- **Not verified:** the licence of the catalogue metadata, as distinct from the book texts, because the page that may state it is on the blocked site.

## Open Library

### What we use

Monthly dumps, read through `https://openlibrary.org/data/ol_dump_<name>_latest.txt.gz`, which redirects to a dated file on archive.org. Sizes from the HTTP headers of the dump of 2026-11-30, read on 2026-12-14.

| Dump | Compressed size | Columns |
| --- | --- | --- |
| Authors | 793,263,272 bytes | Type, key, revision, last modified, JSON |
| Works | 4,123,004,703 bytes | Type, key, revision, last modified, JSON |
| Ratings | 9,543,143 bytes | Work key, edition key, rating, date |
| Reading log | 128,147,516 bytes | Work key, edition key, shelf, date |
| **Total** | **5,053,958,634 bytes** | |
| Editions (not planned) | 12,739,698,596 bytes | Type, key, revision, last modified, JSON |

The four dumps together are just above the 5 GB threshold of `CLAUDE.md`, so the download in phase 4 needs confirmation.

### Format

Checked on the first rows of each file (6,473 ratings, 7,268 reading log entries, 16,222 works, 17,095 authors), without downloading the whole files. **These rows are not a random sample:** the percentages are indicative and must be measured again in phase 5.

- All files are tab-separated and gzip-compressed, without a header.
- Ratings go from 1 to 5. A missing edition is written as `\N`.
- The reading log has four shelves: `Want to Read`, `Currently Reading`, `Already Read` and `Stopped Reading`. Most entries are `Want to Read`.
- Ratings and reading log only have the date, without the time.
- Ratings and reading log have no user identifier: there is nothing to anonymise.
- Works have no language field. Language is only on editions.
- `first_publish_date` is present in 47.9% of the works read, `subjects` in 56.8%.
- `birth_date` is present in 8.6% of the authors read.
- **Measured again in step 5.2.2** on the 1% sample of works taken with a hash of the key (D31, 421,002 works, `docs/metrics.md`): `first_publish_date` in 10.5% of the works, `subjects` in 49.3%; `birth_date` in 20.0% of the 385,229 authors named by those works (not a sample of all authors). The first rows overstated the dates of works by more than four times.

### Consequences for the project

- **The language filter cannot be applied to works alone**, and the publication year is missing for many of them. The subset follows from this (D2).
- **Streaming would be a simulation**, because events have no time of day.
- **Past dumps are available** on archive.org (`ol_exports` collection), so the incremental load can be tested with two real snapshots.
- **The `_latest` URL changes target every month.** The real date must be read from the redirect and saved in the manifest, otherwise two runs could mix different dumps.

### Licence

CC0 according to the open source version. The dump page itself does not state a licence.
