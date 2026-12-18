-- Reloads the pairs of works and authors. Every work of dim_work has at least one row:
-- a work without an author, or with an author missing from dim_author, gets the "Unknown"
-- author, so a query by author never loses a work.
-- Input: lh_silver.dbo.ol_work_authors, dbo.dim_work, dbo.dim_author. Output: dbo.bridge_work_author.
-- Run it inside usp_load_gold, after the dimensions.
CREATE PROCEDURE [dbo].[usp_load_bridge_work_author]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[ol_work_authors])
        THROW 50005, 'lh_silver.dbo.ol_work_authors is empty: bridge_work_author was not changed.', 1;

    TRUNCATE TABLE [dbo].[bridge_work_author];

    INSERT INTO [dbo].[bridge_work_author] ([work_sk], [author_sk])
    SELECT DISTINCT                              -- two missing authors of one work give one "Unknown" row
           w.[work_sk],
           COALESCE(a.[author_sk], -1)
    FROM [dbo].[dim_work] AS w
    LEFT JOIN [lh_silver].[dbo].[ol_work_authors] AS wa
        ON wa.[work_key] = w.[work_key]
    LEFT JOIN [dbo].[dim_author] AS a
        ON a.[author_key] = wa.[author_key];
END;


GO
