-- Reloads fact_rating: one row per event of silver (D3 and D4 in docs/decisions.md).
-- An event whose work is not in dim_work gets the "Unknown" work, key -1 (D36). Silver already
-- drops these events (D37), so this is a guard: it is used only if the silver tables disagree.
-- Input: lh_silver.dbo.ol_ratings, dbo.dim_work. Output: dbo.fact_rating.
-- Run it inside usp_load_gold, after the dimensions.
CREATE PROCEDURE [dbo].[usp_load_fact_rating]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[ol_ratings])
        THROW 50006, 'lh_silver.dbo.ol_ratings is empty: fact_rating was not changed.', 1;

    -- The events have no key to merge on, and silver always holds all of them.
    TRUNCATE TABLE [dbo].[fact_rating];

    INSERT INTO [dbo].[fact_rating] ([work_sk], [date_sk], [rating])
    SELECT COALESCE(w.[work_sk], -1),
           YEAR(e.[rating_date]) * 10000 + MONTH(e.[rating_date]) * 100 + DAY(e.[rating_date]),   -- same rule as dim_date
           e.[rating]
    FROM [lh_silver].[dbo].[ol_ratings] AS e
    LEFT JOIN [dbo].[dim_work] AS w
        ON w.[work_key] = e.[work_key];
END;


GO
