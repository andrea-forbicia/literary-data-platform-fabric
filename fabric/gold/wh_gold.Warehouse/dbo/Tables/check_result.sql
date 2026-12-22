CREATE TABLE [dbo].[check_result] (
    [run_id]     VARCHAR (50)   NOT NULL,
    [checked_at] DATETIME2 (6)  NOT NULL,
    [check_name] VARCHAR (200)  NOT NULL,
    [table_name] VARCHAR (100)  NOT NULL,
    [severity]   VARCHAR (20)   NOT NULL,
    [status]     VARCHAR (20)   NOT NULL,
    [wrong_rows] BIGINT         NULL,
    [error]      VARCHAR (1000) NULL
);


GO
