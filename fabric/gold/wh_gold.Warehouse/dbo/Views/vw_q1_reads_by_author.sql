-- Q1: which authors are read the most? One row per author with at least one "Already Read" entry.
-- A work counts for each of its authors, so the rows must never be added up:
-- the total is in the fact table (rules in docs/data-model.md).
-- The "Unknown" row adds up all the works with a missing author: it is kept so that no entry
-- is lost, but it is not a person, so a ranking filters it out (author_key <> 'UNKNOWN').
CREATE VIEW [dbo].[vw_q1_reads_by_author]
AS
SELECT a.[author_key],
       a.[name],
       COUNT(DISTINCT f.[work_sk]) AS [works_read],
       COUNT(*)                    AS [read_entries]
FROM [dbo].[fact_reading_log] AS f
JOIN [dbo].[bridge_work_author] AS b
    ON b.[work_sk] = f.[work_sk]
JOIN [dbo].[dim_author] AS a
    ON a.[author_sk] = b.[author_sk]
WHERE f.[shelf] = 'Already Read'
GROUP BY a.[author_key], a.[name];


GO
