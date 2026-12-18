-- Trial procedure of phase 7 (D64 in docs/decisions.md), to be removed after the test.
-- It checks that a procedure of the SQL database project can read lh_silver,
-- which is another database, with a three-part name. It only reads.
CREATE PROCEDURE [dbo].[usp_test_read_silver]
AS
BEGIN
    SET NOCOUNT ON;

    SELECT 'ol_works' AS table_name, COUNT_BIG(*) AS row_count
    FROM [lh_silver].[dbo].[ol_works]
    UNION ALL
    SELECT 'work_book_links', COUNT_BIG(*)
    FROM [lh_silver].[dbo].[work_book_links];
END;

GO
