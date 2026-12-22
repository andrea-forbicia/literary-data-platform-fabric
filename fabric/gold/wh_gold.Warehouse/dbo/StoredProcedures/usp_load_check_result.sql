-- Reloads check_result with the results of the last run of the quality checks (D98 in docs/decisions.md),
-- for the quality page of the report. In pl_load_gold it is the run of quality_silver just before this load.
-- Input: lh_silver.quality.check_results. Output: dbo.check_result.
-- Run it inside usp_load_gold.
CREATE PROCEDURE [dbo].[usp_load_check_result]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[quality].[check_results])
        THROW 50008, 'lh_silver.quality.check_results is empty: check_result was not changed.', 1;

    -- Only the last run is kept, so a full reload is simpler than a MERGE.
    TRUNCATE TABLE [dbo].[check_result];

    -- Every result of a run has the same checked_at, the start of the run: the latest one is the last run.
    INSERT INTO [dbo].[check_result] ([run_id], [checked_at], [check_name], [table_name],
                                      [severity], [status], [wrong_rows], [error])
    SELECT c.[run_id], c.[checked_at], c.[check_name], c.[table_name],
           c.[severity], c.[status], c.[wrong_rows], c.[error]
    FROM [lh_silver].[quality].[check_results] AS c
    WHERE c.[run_id] = (SELECT TOP 1 [run_id]
                        FROM [lh_silver].[quality].[check_results]
                        ORDER BY [checked_at] DESC);
END;


GO
