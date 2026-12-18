-- Adds the "Unknown" row, with key -1, to dim_work and dim_author when it is missing.
-- The facts and the bridge point to it when their work or author is not in the dimension
-- (D35 and D36 in docs/decisions.md), so a join with the dimension never loses rows.
-- Output: dbo.dim_work, dbo.dim_author. Run it before the load of the facts.
CREATE PROCEDURE [dbo].[usp_insert_unknown_rows]
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM [dbo].[dim_work] WHERE [work_sk] = -1)
    BEGIN
        -- IDENTITY_INSERT allows a value chosen here in the IDENTITY column.
        SET IDENTITY_INSERT [dbo].[dim_work] ON;
        INSERT INTO [dbo].[dim_work] ([work_sk], [work_key], [title], [first_publish_year], [first_publish_decade], [is_on_gutenberg])
        VALUES (-1, 'UNKNOWN', 'Unknown', NULL, NULL, NULL);
        SET IDENTITY_INSERT [dbo].[dim_work] OFF;
        -- Required after IDENTITY_INSERT, so that the generated keys stay unique.
        DBCC CHECKIDENT ('dbo.dim_work', RESEED);
    END;

    IF NOT EXISTS (SELECT 1 FROM [dbo].[dim_author] WHERE [author_sk] = -1)
    BEGIN
        SET IDENTITY_INSERT [dbo].[dim_author] ON;
        INSERT INTO [dbo].[dim_author] ([author_sk], [author_key], [name], [birth_year], [death_year])
        VALUES (-1, 'UNKNOWN', 'Unknown', NULL, NULL);
        SET IDENTITY_INSERT [dbo].[dim_author] OFF;
        DBCC CHECKIDENT ('dbo.dim_author', RESEED);
    END;
END;


GO
