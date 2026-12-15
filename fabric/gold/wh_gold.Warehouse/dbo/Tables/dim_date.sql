CREATE TABLE [dbo].[dim_date] (
    [date_sk]   INT  NOT NULL,
    [full_date] DATE NOT NULL,
    [year]      INT  NOT NULL,
    [month]     INT  NOT NULL
);


GO

ALTER TABLE [dbo].[dim_date]
    ADD CONSTRAINT [pk_dim_date] PRIMARY KEY NONCLUSTERED ([date_sk] ASC) NOT ENFORCED;


GO