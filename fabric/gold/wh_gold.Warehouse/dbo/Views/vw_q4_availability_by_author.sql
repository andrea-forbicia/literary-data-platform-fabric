-- Q4: what share of the works of each author is available on Project Gutenberg?
-- A work counts for each of its authors, so the rows must never be added up.
-- The "Unknown" work is left out; a work without an author is under the "Unknown" author.
CREATE VIEW [dbo].[vw_q4_availability_by_author]
AS
SELECT a.[author_key],
       a.[name],
       COUNT(*)                                AS [works],
       SUM(CAST(w.[is_on_gutenberg] AS INT))   AS [works_on_gutenberg],
       CAST(100.0 * SUM(CAST(w.[is_on_gutenberg] AS INT)) / COUNT(*) AS DECIMAL(5, 1)) AS [share_percent]
FROM [dbo].[dim_work] AS w
JOIN [dbo].[bridge_work_author] AS b
    ON b.[work_sk] = w.[work_sk]
JOIN [dbo].[dim_author] AS a
    ON a.[author_sk] = b.[author_sk]
WHERE w.[work_sk] <> -1
GROUP BY a.[author_key], a.[name];


GO
