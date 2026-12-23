CREATE TABLE [dbo].[work_book_link] (
    [work_sk]    BIGINT        NOT NULL,
    [ebook_id]   INT           NOT NULL,
    [score]      FLOAT (53)    NOT NULL,
    [match_rule] VARCHAR (200) NOT NULL
);


GO

ALTER TABLE [dbo].[work_book_link]
    ADD CONSTRAINT [fk_work_book_link_dim_work] FOREIGN KEY ([work_sk]) REFERENCES [dbo].[dim_work] ([work_sk]) NOT ENFORCED;


GO
