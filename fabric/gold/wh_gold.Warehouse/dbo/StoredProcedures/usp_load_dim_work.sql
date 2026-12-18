-- Loads dim_work from silver: one row per work, with the values of the last snapshot
-- (SCD type 1, D66 in docs/decisions.md).
-- Input: lh_silver.dbo.ol_works, lh_silver.dbo.work_book_links. Output: dbo.dim_work.
-- The surrogate key of a work already loaded never changes (D65).
CREATE PROCEDURE [dbo].[usp_load_dim_work]
AS
BEGIN
    SET NOCOUNT ON;

    -- With an empty source the MERGE would delete every work (D67).
    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[ol_works])
        THROW 50001, 'lh_silver.dbo.ol_works is empty: dim_work was not changed.', 1;

    -- With no links every work would be marked as not available on Gutenberg.
    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[work_book_links])
        THROW 50002, 'lh_silver.dbo.work_book_links is empty: dim_work was not changed.', 1;

    MERGE [dbo].[dim_work] AS t
    USING (
        SELECT w.[work_key],
               w.[title],
               w.[first_publish_year],
               w.[first_publish_year] / 10 * 10 AS [first_publish_decade],   -- integer division: 1899 gives 1890
               CAST(CASE WHEN l.[work_key] IS NULL THEN 0 ELSE 1 END AS BIT) AS [is_on_gutenberg]
        FROM [lh_silver].[dbo].[ol_works] AS w
        LEFT JOIN (SELECT DISTINCT [work_key]                               -- a work can have several ebooks
                   FROM [lh_silver].[dbo].[work_book_links]) AS l
            ON l.[work_key] = w.[work_key]
    ) AS s
    ON t.[work_key] = s.[work_key]
    -- IS DISTINCT FROM also sees a change from or to null, which <> does not.
    WHEN MATCHED AND (t.[title]                IS DISTINCT FROM s.[title]
                   OR t.[first_publish_year]   IS DISTINCT FROM s.[first_publish_year]
                   OR t.[first_publish_decade] IS DISTINCT FROM s.[first_publish_decade]
                   OR t.[is_on_gutenberg]      IS DISTINCT FROM s.[is_on_gutenberg])
        THEN UPDATE SET [title]                = s.[title],
                        [first_publish_year]   = s.[first_publish_year],
                        [first_publish_decade] = s.[first_publish_decade],
                        [is_on_gutenberg]      = s.[is_on_gutenberg]
    WHEN NOT MATCHED BY TARGET
        THEN INSERT ([work_key], [title], [first_publish_year], [first_publish_decade], [is_on_gutenberg])
             VALUES (s.[work_key], s.[title], s.[first_publish_year], s.[first_publish_decade], s.[is_on_gutenberg])
    -- -1 is the "Unknown" work (step 7.4), which is never in the source.
    WHEN NOT MATCHED BY SOURCE AND t.[work_sk] <> -1
        THEN DELETE;
END;


GO
