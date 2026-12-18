-- Loads dim_author from silver: one row per author, with the values of the last snapshot
-- (SCD type 1, D66 in docs/decisions.md).
-- Input: lh_silver.dbo.ol_authors. Output: dbo.dim_author.
-- The surrogate key of an author already loaded never changes (D65).
CREATE PROCEDURE [dbo].[usp_load_dim_author]
AS
BEGIN
    SET NOCOUNT ON;

    -- With an empty source the MERGE would delete every author (D67).
    IF NOT EXISTS (SELECT 1 FROM [lh_silver].[dbo].[ol_authors])
        THROW 50003, 'lh_silver.dbo.ol_authors is empty: dim_author was not changed.', 1;

    MERGE [dbo].[dim_author] AS t
    USING (
        SELECT [author_key], [name], [birth_year], [death_year]
        FROM [lh_silver].[dbo].[ol_authors]
    ) AS s
    ON t.[author_key] = s.[author_key]
    -- IS DISTINCT FROM also sees a change from or to null, which <> does not.
    WHEN MATCHED AND (t.[name]       IS DISTINCT FROM s.[name]
                   OR t.[birth_year] IS DISTINCT FROM s.[birth_year]
                   OR t.[death_year] IS DISTINCT FROM s.[death_year])
        THEN UPDATE SET [name]       = s.[name],
                        [birth_year] = s.[birth_year],
                        [death_year] = s.[death_year]
    WHEN NOT MATCHED BY TARGET
        THEN INSERT ([author_key], [name], [birth_year], [death_year])
             VALUES (s.[author_key], s.[name], s.[birth_year], s.[death_year])
    -- -1 is the "Unknown" author (step 7.4), which is never in the source.
    WHEN NOT MATCHED BY SOURCE AND t.[author_sk] <> -1
        THEN DELETE;
END;


GO
