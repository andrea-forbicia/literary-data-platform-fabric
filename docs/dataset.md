# Dataset

Sources of the project. The reference is [`docs/dataset.md` of `literary-data-platform`](https://github.com/andrea-forbicia/literary-data-platform/blob/main/docs/dataset.md): sources, access rules and subset are the same. This file records what this project uses and where it differs.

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

**Difference from the open source version:** the book texts are not downloaded.

### Columns

| Column | Content | Use |
| --- | --- | --- |
| `Text#` | Ebook ID, unique | Key |
| `Type` | Text, Sound, Dataset, Image and others (7 values) | Filter: `Text` only |
| `Issued` | Date the book entered Project Gutenberg | Not the publication year |
| `Title` | Title, with a line break in 10,943 records | Matching with Open Library |
| `Language` | One or more language codes | Filter: English |
| `Authors` | Free text with life dates, for example `Jefferson, Thomas, 1743-1826`; empty in 165 records | Matching with Open Library |
| `Subjects`, `LoCC`, `Bookshelves` | Subjects, Library of Congress class, shelves | Candidates for the fiction filter |

`Authors`, `Subjects`, `LoCC` and `Bookshelves` hold several values separated by `"; "`.

### Consequences for the project

- **Quoted fields contain line breaks**, so the file has 91,015 physical lines for 79,769 records. It must be read as multi-line CSV, never line by line.
- **There is no publication year.** The 1800-1930 period cannot be applied to this source directly: it is either estimated from the authors' life dates or taken from the linked Open Library work. Decided in step 1.6.
- **There is no author ID.** Authors are identified by name and life dates.
- **The same title can appear several times**, as different editions or split into parts. The matching must allow several ebooks for one work.
- **The mirror only serves the current catalogue.** Past snapshots cannot be downloaded, so the incremental load cannot be tested with old Gutenberg files.

### Access rules and licence

- Catalogue files from a mirror are an allowed route; automated access to the pages of `www.gutenberg.org` is not. Read by the open source version on 2026-12-08.
- The CSV is declared as updated weekly, but on 2026-12-14 it was more than a month old. The pipeline must treat an unchanged file as normal, not as an error.
- **To be verified:** the licence of the catalogue metadata, as distinct from the book texts. The site refused the connection on 2026-12-14.

## Open Library

To be analysed in steps 1.3-1.5.
