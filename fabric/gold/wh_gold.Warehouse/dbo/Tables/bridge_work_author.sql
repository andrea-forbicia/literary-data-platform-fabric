CREATE TABLE [dbo].[bridge_work_author] (
    [work_sk]   BIGINT NOT NULL,
    [author_sk] BIGINT NOT NULL
);


GO

ALTER TABLE [dbo].[bridge_work_author]
    ADD CONSTRAINT [pk_bridge_work_author] PRIMARY KEY NONCLUSTERED ([work_sk] ASC, [author_sk] ASC) NOT ENFORCED;


GO

ALTER TABLE [dbo].[bridge_work_author]
    ADD CONSTRAINT [fk_bridge_work_author_dim_work] FOREIGN KEY ([work_sk]) REFERENCES [dbo].[dim_work] ([work_sk]) NOT ENFORCED;


GO

ALTER TABLE [dbo].[bridge_work_author]
    ADD CONSTRAINT [fk_bridge_work_author_dim_author] FOREIGN KEY ([author_sk]) REFERENCES [dbo].[dim_author] ([author_sk]) NOT ENFORCED;


GO
