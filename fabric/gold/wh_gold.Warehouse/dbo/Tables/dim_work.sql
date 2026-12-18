CREATE TABLE [dbo].[dim_work] (
    [work_sk]              BIGINT         IDENTITY NOT NULL,
    [work_key]             VARCHAR (50)   NOT NULL,
    [title]                VARCHAR (2000) NULL,
    [first_publish_year]   INT            NULL,
    [first_publish_decade] INT            NULL,
    [is_on_gutenberg]      BIT            NULL
);


GO

ALTER TABLE [dbo].[dim_work]
    ADD CONSTRAINT [pk_dim_work] PRIMARY KEY NONCLUSTERED ([work_sk] ASC) NOT ENFORCED;


GO
