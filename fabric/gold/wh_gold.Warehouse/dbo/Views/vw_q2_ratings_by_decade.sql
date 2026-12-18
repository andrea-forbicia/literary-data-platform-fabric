-- Q2: how do ratings change with the decade of first publication?
-- The decade is that of the work, not of the rating. The average is always shown with
-- the number of ratings behind it. Ratings of the "Unknown" work have a null decade.
CREATE VIEW [dbo].[vw_q2_ratings_by_decade]
AS
SELECT w.[first_publish_decade],
       COUNT(DISTINCT f.[work_sk])                           AS [rated_works],
       COUNT(*)                                              AS [ratings],
       -- Without the cast, the average of an INT column is cut to an integer.
       CAST(AVG(CAST(f.[rating] AS FLOAT)) AS DECIMAL(4, 2)) AS [average_rating]
FROM [dbo].[fact_rating] AS f
JOIN [dbo].[dim_work] AS w
    ON w.[work_sk] = f.[work_sk]
GROUP BY w.[first_publish_decade];


GO
