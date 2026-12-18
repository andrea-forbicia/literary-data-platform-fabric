-- Adds to dim_date the missing days, for whole years: from 1 January of the year of the
-- first event to 31 December of the year of the last one (D68 in docs/decisions.md).
-- Input: lh_silver.dbo.ol_ratings, lh_silver.dbo.ol_reading_log. Output: dbo.dim_date.
-- Days already in the table are never changed or deleted.
CREATE PROCEDURE [dbo].[usp_load_dim_date]
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @first_year INT, @last_year INT;

    SELECT @first_year = MIN([event_year]), @last_year = MAX([event_year])
    FROM (SELECT YEAR([rating_date]) AS [event_year] FROM [lh_silver].[dbo].[ol_ratings]
          UNION ALL
          SELECT YEAR([log_date]) FROM [lh_silver].[dbo].[ol_reading_log]) AS e;

    IF @first_year IS NULL
        THROW 50004, 'No event in silver: dim_date was not changed.', 1;

    DECLARE @first_day DATE = DATEFROMPARTS(@first_year, 1, 1);
    DECLARE @day_count INT  = DATEDIFF(DAY, @first_day, DATEFROMPARTS(@last_year, 12, 31));

    INSERT INTO [dbo].[dim_date] ([date_sk], [full_date], [year], [month])
    SELECT YEAR(d.[full_date]) * 10000 + MONTH(d.[full_date]) * 100 + DAY(d.[full_date]),   -- 20261130
           d.[full_date],
           YEAR(d.[full_date]),
           MONTH(d.[full_date])
    FROM (SELECT DATEADD(DAY, [value], @first_day) AS [full_date]
          FROM GENERATE_SERIES(0, @day_count)) AS d
    WHERE NOT EXISTS (SELECT 1 FROM [dbo].[dim_date] AS t WHERE t.[full_date] = d.[full_date]);
END;


GO
