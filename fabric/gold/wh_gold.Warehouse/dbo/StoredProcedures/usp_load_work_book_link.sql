-- Reloads work_book_link: one row per pair matched in phase 6, with the surrogate key of its work (D98 in
-- docs/decisions.md), for the matching part of the quality page of the report.
-- A pair whose work is not in dim_work gets the "Unknown" work, key -1, as in the facts (D36): the check
-- work_book_links_in_ol_works blocks this case before gold, so it is only a guard.
-- Input: lh_silver.dbo.work_book_links, dbo.dim_work. Output: dbo.work_book_link.
-- Run it inside usp_load_gold, after dim_work.
CREATE PROCEDURE [dbo].[usp_load_work_book_link]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[work_book_links])
        THROW 50009, 'lh_silver.dbo.work_book_links is empty: work_book_link was not changed.', 1;

    -- Silver rewrites every pair at every run (D59), so gold does the same.
    TRUNCATE TABLE [dbo].[work_book_link];

    INSERT INTO [dbo].[work_book_link] ([work_sk], [ebook_id], [score], [match_rule])
    SELECT COALESCE(w.[work_sk], -1),
           l.[ebook_id],
           l.[score],
           l.[match_rule]
    FROM [lh_silver].[dbo].[work_book_links] AS l
    LEFT JOIN [dbo].[dim_work] AS w
        ON w.[work_key] = l.[work_key];
END;


GO
