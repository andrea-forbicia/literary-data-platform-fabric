-- Q1: which works are read the most? One row per work with at least one "Already Read" entry.
CREATE VIEW [dbo].[vw_q1_reads_by_work]
AS
SELECT w.[work_key],
       w.[title],
       w.[first_publish_year],
       COUNT(*) AS [read_entries]
FROM [dbo].[fact_reading_log] AS f
JOIN [dbo].[dim_work] AS w
    ON w.[work_sk] = f.[work_sk]
WHERE f.[shelf] = 'Already Read'
GROUP BY w.[work_key], w.[title], w.[first_publish_year];


GO
