CREATE TABLE [dbo].[dim_author] (
    [author_sk]  BIGINT        IDENTITY NOT NULL,
    [author_key] VARCHAR (50)  NOT NULL,
    [name]       VARCHAR (500) NULL,
    [birth_year] INT           NULL,
    [death_year] INT           NULL
);


GO

ALTER TABLE [dbo].[dim_author]
    ADD CONSTRAINT [pk_dim_author] PRIMARY KEY NONCLUSTERED ([author_sk] ASC) NOT ENFORCED;


GO
