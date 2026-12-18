CREATE TABLE [dbo].[fact_rating] (
    [work_sk] BIGINT NOT NULL,
    [date_sk] INT    NOT NULL,
    [rating]  INT    NOT NULL
);


GO

ALTER TABLE [dbo].[fact_rating]
    ADD CONSTRAINT [fk_fact_rating_dim_work] FOREIGN KEY ([work_sk]) REFERENCES [dbo].[dim_work] ([work_sk]) NOT ENFORCED;


GO

ALTER TABLE [dbo].[fact_rating]
    ADD CONSTRAINT [fk_fact_rating_dim_date] FOREIGN KEY ([date_sk]) REFERENCES [dbo].[dim_date] ([date_sk]) NOT ENFORCED;


GO
