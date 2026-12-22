-- Loads the whole gold layer from silver. This is the procedure the pipeline runs.
-- Dimensions, bridge, facts and the quality tables (D98) change in one transaction (D67 in docs/decisions.md):
-- if a step fails, everything goes back to the data of the last good load.
CREATE PROCEDURE [dbo].[usp_load_gold]
AS
BEGIN
    SET NOCOUNT ON;

    -- Outside the transaction: it writes only the first time, and an "Unknown" row
    -- that stays after a failed load does no harm.
    EXEC [dbo].[usp_insert_unknown_rows];

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Dimensions first: the bridge and the facts read their surrogate keys.
        EXEC [dbo].[usp_load_dim_date];
        EXEC [dbo].[usp_load_dim_work];
        EXEC [dbo].[usp_load_dim_author];
        EXEC [dbo].[usp_load_bridge_work_author];
        EXEC [dbo].[usp_load_fact_rating];
        EXEC [dbo].[usp_load_fact_reading_log];
        -- Data of the quality page of the report (D98), in the same transaction as the star schema.
        EXEC [dbo].[usp_load_work_book_link];
        EXEC [dbo].[usp_load_check_result];

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;
        -- Raise the error again, so that the pipeline sees the failure.
        THROW;
    END CATCH;
END;


GO
