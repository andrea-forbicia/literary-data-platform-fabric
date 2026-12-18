-- Reloads fact_reading_log: one row per event of silver (D3 and D4 in docs/decisions.md).
-- An event whose work is not in dim_work gets the "Unknown" work, key -1 (D36). Silver already
-- drops these events (D37), so this is a guard: it is used only if the silver tables disagree.
-- Input: lh_silver.dbo.ol_reading_log, dbo.dim_work. Output: dbo.fact_reading_log.
-- Run it inside usp_load_gold, after the dimensions.
CREATE PROCEDURE [dbo].[usp_load_fact_reading_log]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[ol_reading_log])
        THROW 50007, 'lh_silver.dbo.ol_reading_log is empty: fact_reading_log was not changed.', 1;

    -- The events have no key to merge on, and silver always holds all of them.
    TRUNCATE TABLE [dbo].[fact_reading_log];

    INSERT INTO [dbo].[fact_reading_log] ([work_sk], [date_sk], [shelf])
    SELECT COALESCE(w.[work_sk], -1),
           YEAR(e.[log_date]) * 10000 + MONTH(e.[log_date]) * 100 + DAY(e.[log_date]),   -- same rule as dim_date
           e.[shelf]
    FROM [lh_silver].[dbo].[ol_reading_log] AS e
    LEFT JOIN [dbo].[dim_work] AS w
        ON w.[work_key] = e.[work_key];
END;


GO
