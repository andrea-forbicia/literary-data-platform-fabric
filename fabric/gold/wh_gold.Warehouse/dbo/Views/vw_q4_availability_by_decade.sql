-- Q4: what share of the works is available on Project Gutenberg, by decade of publication?
-- The "Unknown" work is left out.
CREATE VIEW [dbo].[vw_q4_availability_by_decade]
AS
SELECT w.[first_publish_decade],
       COUNT(*)                                AS [works],
       SUM(CAST(w.[is_on_gutenberg] AS INT))   AS [works_on_gutenberg],
       CAST(100.0 * SUM(CAST(w.[is_on_gutenberg] AS INT)) / COUNT(*) AS DECIMAL(5, 1)) AS [share_percent]
FROM [dbo].[dim_work] AS w
WHERE w.[work_sk] <> -1
GROUP BY w.[first_publish_decade];


GO
