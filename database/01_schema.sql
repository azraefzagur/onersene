SET XACT_ABORT ON;

BEGIN TRANSACTION;

CREATE TABLE dbo.Categories (
    Id int NOT NULL CONSTRAINT PK_Categories PRIMARY KEY,
    Name nvarchar(100) NOT NULL,
    MapIcon nvarchar(50) NOT NULL,
    Image nvarchar(2048) NOT NULL,
    CONSTRAINT CK_Categories_Id CHECK (Id > 0),
    CONSTRAINT CK_Categories_Name CHECK (LEN(LTRIM(Name)) > 0),
    CONSTRAINT CK_Categories_MapIcon CHECK (LEN(LTRIM(MapIcon)) > 0),
    CONSTRAINT CK_Categories_Image CHECK (LEN(LTRIM(Image)) > 0)
);

CREATE TABLE dbo.Businesses (
    Id int NOT NULL CONSTRAINT PK_Businesses PRIMARY KEY,
    CategoryId int NOT NULL,
    Name nvarchar(150) NOT NULL,
    Latitude decimal(8, 6) NOT NULL,
    Longitude decimal(9, 6) NOT NULL,
    Address nvarchar(300) NOT NULL,
    Rating decimal(2, 1) NOT NULL,
    Description nvarchar(1000) NOT NULL,
    CONSTRAINT FK_Businesses_Categories FOREIGN KEY (CategoryId) REFERENCES dbo.Categories (Id),
    CONSTRAINT CK_Businesses_Id CHECK (Id > 0),
    CONSTRAINT CK_Businesses_Name CHECK (LEN(LTRIM(Name)) > 0),
    CONSTRAINT CK_Businesses_Latitude CHECK (Latitude BETWEEN -90 AND 90),
    CONSTRAINT CK_Businesses_Longitude CHECK (Longitude BETWEEN -180 AND 180),
    CONSTRAINT CK_Businesses_Address CHECK (LEN(LTRIM(Address)) > 0),
    CONSTRAINT CK_Businesses_Rating CHECK (Rating BETWEEN 0 AND 5),
    CONSTRAINT CK_Businesses_Description CHECK (LEN(LTRIM(Description)) > 0)
);

CREATE INDEX IX_Businesses_CategoryId ON dbo.Businesses (CategoryId);

COMMIT TRANSACTION;
