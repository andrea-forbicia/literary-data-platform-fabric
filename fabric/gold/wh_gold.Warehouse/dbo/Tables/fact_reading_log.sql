CREATE TABLE [dbo].[fact_reading_log] (
    [work_sk] BIGINT       NOT NULL,
    [date_sk] INT          NOT NULL,
    [shelf]   VARCHAR (50) NOT NULL
);


GO

ALTER TABLE [dbo].[fact_reading_log]
    ADD CONSTRAINT [fk_fact_reading_log_dim_work] FOREIGN KEY ([work_sk]) REFERENCES [dbo].[dim_work] ([work_sk]) NOT ENFORCED;


GO

ALTER TABLE [dbo].[fact_reading_log]
    ADD CONSTRAINT [fk_fact_reading_log_dim_date] FOREIGN KEY ([date_sk]) REFERENCES [dbo].[dim_date] ([date_sk]) NOT ENFORCED;


GO
