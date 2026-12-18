-- Q3: are works available on Project Gutenberg read more than the others?
-- It starts from dim_work, so the works never read count as zero: without them the
-- average and the median would be too high. The "Unknown" work is left out.
CREATE VIEW [dbo].[vw_q3_reads_by_availability]
AS
SELECT r.[is_on_gutenberg],
       COUNT(*)                                                                        AS [works],
       SUM(CASE WHEN r.[read_entries] > 0 THEN 1 ELSE 0 END)                           AS [works_read],
       SUM(r.[read_entries])                                                           AS [read_entries],
       CAST(AVG(CAST(r.[read_entries] AS FLOAT)) AS DECIMAL(10, 2))                    AS [average_per_work],
       CAST(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY r.[read_entries]) AS DECIMAL(10, 2)) AS [median_per_work]
FROM (
    SELECT w.[work_sk],
           w.[is_on_gutenberg],
           COUNT(f.[work_sk]) AS [read_entries]   -- counts the events, 0 when the left join finds none
    FROM [dbo].[dim_work] AS w
    LEFT JOIN [dbo].[fact_reading_log] AS f
        ON f.[work_sk] = w.[work_sk]
       AND f.[shelf] = 'Already Read'             -- here and not in WHERE, which would drop the unread works
    WHERE w.[work_sk] <> -1
    GROUP BY w.[work_sk], w.[is_on_gutenberg]
) AS r
GROUP BY r.[is_on_gutenberg];


GO
