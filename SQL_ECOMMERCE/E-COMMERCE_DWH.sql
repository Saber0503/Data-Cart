CREATE DATABASE ECommerce_DWH;
USE ECommerce_DWH

CREATE TABLE dbo.Dim_Date (
    Date_Key   INT         NOT NULL PRIMARY KEY,   -- yyyymmdd
    Full_Date  DATE        NOT NULL,
    [Year]     INT,
    [Quarter]  INT,
    [Month]    INT,
    Month_Name VARCHAR(20),
    [Day]      INT,
    Day_Name   VARCHAR(20),
    Is_Weekend BIT
);

INSERT INTO dbo.Dim_Date VALUES (-1, '1900-01-01', 0, 0, 0, 'Unknown', 0, 'Unknown', 0);

DECLARE @start DATE = (SELECT MIN(TRY_CONVERT(DATE, Order_Date)) FROM ECommerce_Staging1.dbo.Orders);
DECLARE @end   DATE = DATEADD(YEAR, 1, (SELECT MAX(TRY_CONVERT(DATE, Order_Date)) FROM ECommerce_Staging1.dbo.Orders));

;WITH d AS (
    SELECT @start AS dt
    UNION ALL
    SELECT DATEADD(DAY, 1, dt) FROM d WHERE dt < @end
)
INSERT INTO dbo.Dim_Date
SELECT CONVERT(INT, CONVERT(CHAR(8), dt, 112)),
       dt, YEAR(dt), DATEPART(QUARTER, dt), MONTH(dt),
       DATENAME(MONTH, dt), DAY(dt), DATENAME(WEEKDAY, dt),
       CASE WHEN DATENAME(WEEKDAY, dt) IN ('Friday', 'Saturday') THEN 1 ELSE 0 END
FROM d
OPTION (MAXRECURSION 0);

SELECT * FROM Dim_Date

CREATE TABLE dbo.Dim_Customer (
    Customer_Key   INT IDENTITY(1,1) PRIMARY KEY,
    Customer_ID    INT         NOT NULL UNIQUE,
    Name           NVARCHAR(100),
    Gender         NVARCHAR(50),
    Age            INT,
    City           NVARCHAR(50),
    Country        NVARCHAR(50),
    Phone_Number   NVARCHAR(30),
    Signup_Date    DATE,
    Feedback_Score DECIMAL(4,1)
);



CREATE TABLE dbo.Dim_Product (
    Product_Key         INT IDENTITY(1,1) PRIMARY KEY,
    Product_ID          BIGINT         NOT NULL UNIQUE,
    Product_Name        NVARCHAR(200),
    Category_Name       NVARCHAR(255),
    Top_Category        NVARCHAR(100),
    Rating              REAL           NULL,
    Rating_Count        BIGINT,
    Price               DECIMAL(18,0),
    Original_Price      DECIMAL(18,0),
    Discount_Percentage REAL           NULL,
    In_Stock            BIT,
    Stock_Quantity      BIGINT
);



CREATE TABLE dbo.Dim_Order_Status (
    Order_Status_Key INT IDENTITY(1,1) PRIMARY KEY,
    Order_Status     NVARCHAR(30) NOT NULL UNIQUE
);


CREATE TABLE dbo.Dim_Payment (
    Payment_Key    INT IDENTITY(1,1) PRIMARY KEY,
    Payment_Method NVARCHAR(50) NOT NULL,
    Payment_Status NVARCHAR(30) NOT NULL,
    CONSTRAINT UQ_Dim_Payment UNIQUE (Payment_Method, Payment_Status)
);



CREATE TABLE dbo.Dim_Shipping (
    Shipping_Key     INT IDENTITY(1,1) PRIMARY KEY,
    Carrier          NVARCHAR(50)  NOT NULL,
    Shipping_Method  NVARCHAR(50)  NOT NULL,
    Shipping_Status  NVARCHAR(50)  NOT NULL,
    Origin_Warehouse NVARCHAR(100) NOT NULL,
    Destination_City NVARCHAR(100) NOT NULL,
    CONSTRAINT UQ_Dim_Shipping UNIQUE (Carrier, Shipping_Method, Shipping_Status, Origin_Warehouse, Destination_City)
);


CREATE TABLE dbo.Dim_Return_Reason (
    Return_Reason_Key INT IDENTITY(1,1) PRIMARY KEY,
    Return_Reason     NVARCHAR(100) NOT NULL,
    Item_Condition    NVARCHAR(30)  NOT NULL,
    Return_Status     NVARCHAR(30)  NOT NULL,
    Refund_Method     NVARCHAR(50)  NOT NULL,
    CONSTRAINT UQ_Dim_Return_Reason UNIQUE (Return_Reason, Item_Condition, Return_Status, Refund_Method)
);


SET IDENTITY_INSERT dbo.Dim_Return_Reason ON;
INSERT INTO dbo.Dim_Return_Reason (Return_Reason_Key, Return_Reason, Item_Condition, Return_Status, Refund_Method)
VALUES (-1, 'No Return', 'No Return', 'No Return', 'No Return');
SET IDENTITY_INSERT dbo.Dim_Return_Reason OFF;
/*
CREATE TABLE dbo.Fact_Sales (
    Order_Detail_ID   INT           NOT NULL PRIMARY KEY,
    Order_ID          NVARCHAR(50)  NOT NULL,
    Date_Key          INT           NOT NULL,
    Customer_Key      INT           NOT NULL,
    Product_Key       INT           NOT NULL,
    Order_Status_Key  INT           NOT NULL,
    Payment_Key       INT           NOT NULL,
    Return_Reason_Key INT           NOT NULL,
    Quantity          INT           NOT NULL,
    Unit_Price        INT           NOT NULL,
    Total_Price       DECIMAL(18,0) NOT NULL,
    Quantity_Returned TINYINT       NOT NULL DEFAULT 0,
    Refund_Amount     DECIMAL(18,0) NULL
);


CREATE TABLE dbo.Fact_Shipments (
    Shipment_ID         NVARCHAR(50)  NOT NULL PRIMARY KEY,
    Order_ID            NVARCHAR(50)  NOT NULL,
    Tracking_Number     NVARCHAR(50)  NOT NULL,
    Shipping_Key        INT           NOT NULL,
    Shipped_Date_Key    INT           NOT NULL,
    Estimated_Date_Key  INT           NOT NULL,
    Delivered_Date_Key  INT           NOT NULL,
    Shipping_Cost       DECIMAL(18,0) NOT NULL,
    Delivery_Time_Days  REAL          NULL,
    Delay_Days          INT           NULL
);


CREATE TABLE dbo.Fact_Payments (
    Payment_ID        NVARCHAR(30)  NOT NULL PRIMARY KEY,
    Order_ID          NVARCHAR(50)  NOT NULL,
    Transaction_ID    NVARCHAR(50)  NOT NULL,
    Payment_Key       INT           NOT NULL,
    Payment_Date_Key  INT           NOT NULL,
    Amount            DECIMAL(18,0) NOT NULL
);

*/


IF OBJECT_ID('dbo.Fact_Shipments') IS NOT NULL DROP TABLE dbo.Fact_Shipments;
IF OBJECT_ID('dbo.Fact_Payments')  IS NOT NULL DROP TABLE dbo.Fact_Payments;
IF OBJECT_ID('dbo.Fact_Sales')     IS NOT NULL DROP TABLE dbo.Fact_Sales;

CREATE TABLE dbo.Fact_Sales (
    Order_Detail_ID         INT           NOT NULL PRIMARY KEY,
    Order_ID                NVARCHAR(50)  NOT NULL,
    Date_Key                INT           NOT NULL,
    Shipped_Date_Key        INT           NOT NULL,
    Estimated_Date_Key      INT           NOT NULL,
    Delivered_Date_Key      INT           NOT NULL,
    Customer_Key            INT           NOT NULL,
    Product_Key             INT           NOT NULL,
    Order_Status_Key        INT           NOT NULL,
    Payment_Key             INT           NOT NULL,
    Shipping_Key            INT           NOT NULL,
    Return_Reason_Key       INT           NOT NULL,
    Quantity                INT           NOT NULL,
    Unit_Price              INT           NOT NULL,
    Total_Price             DECIMAL(18,0) NOT NULL,
    Quantity_Returned       TINYINT       NOT NULL DEFAULT 0,
    Refund_Amount           DECIMAL(18,0) NULL,
    Shipping_Cost_Allocated DECIMAL(18,4) NULL,
    Delivery_Time_Days      REAL          NULL,
    Delay_Days              INT           NULL
);

IF NOT EXISTS (SELECT 1 FROM dbo.Dim_Shipping WHERE Shipping_Key = -1)
BEGIN
    SET IDENTITY_INSERT dbo.Dim_Shipping ON;
    INSERT INTO dbo.Dim_Shipping (Shipping_Key, Carrier, Shipping_Method, Shipping_Status, Origin_Warehouse, Destination_City)
    VALUES (-1, 'No Shipment', 'No Shipment', 'No Shipment', 'No Shipment', 'No Shipment');
    SET IDENTITY_INSERT dbo.Dim_Shipping OFF;
END


ALTER TABLE dbo.Fact_Sales ADD
    CONSTRAINT FK_Sales_OrderDate   FOREIGN KEY (Date_Key)           REFERENCES dbo.Dim_Date(Date_Key),
    CONSTRAINT FK_Sales_ShippedDate FOREIGN KEY (Shipped_Date_Key)   REFERENCES dbo.Dim_Date(Date_Key),
    CONSTRAINT FK_Sales_EstDate     FOREIGN KEY (Estimated_Date_Key) REFERENCES dbo.Dim_Date(Date_Key),
    CONSTRAINT FK_Sales_DelivDate   FOREIGN KEY (Delivered_Date_Key) REFERENCES dbo.Dim_Date(Date_Key),
    CONSTRAINT FK_Sales_Customer    FOREIGN KEY (Customer_Key)       REFERENCES dbo.Dim_Customer(Customer_Key),
    CONSTRAINT FK_Sales_Product     FOREIGN KEY (Product_Key)        REFERENCES dbo.Dim_Product(Product_Key),
    CONSTRAINT FK_Sales_Status      FOREIGN KEY (Order_Status_Key)   REFERENCES dbo.Dim_Order_Status(Order_Status_Key),
    CONSTRAINT FK_Sales_Payment     FOREIGN KEY (Payment_Key)        REFERENCES dbo.Dim_Payment(Payment_Key),
    CONSTRAINT FK_Sales_Shipping    FOREIGN KEY (Shipping_Key)       REFERENCES dbo.Dim_Shipping(Shipping_Key),
    CONSTRAINT FK_Sales_Return      FOREIGN KEY (Return_Reason_Key)  REFERENCES dbo.Dim_Return_Reason(Return_Reason_Key);



SELECT * FROM DBO.Dim_Customer
SELECT COUNT(*) AS products FROM dbo.Dim_Product;
SELECT * FROM Dim_Order_Status
SELECT COUNT(*) AS shipping_rows FROM dbo.Dim_Shipping;

select * from Dim_Shipping

SELECT * FROM dbo.Dim_Return_Reason;






select * from Fact_Sales
select * from Dim_Date

SELECT 'Dim_Customer' AS tbl, COUNT(*) AS cnt FROM dbo.Dim_Customer
UNION ALL SELECT 'Dim_Product',       COUNT(*) FROM dbo.Dim_Product
UNION ALL SELECT 'Dim_Order_Status',  COUNT(*) FROM dbo.Dim_Order_Status
UNION ALL SELECT 'Dim_Payment',       COUNT(*) FROM dbo.Dim_Payment
UNION ALL SELECT 'Dim_Shipping',      COUNT(*) FROM dbo.Dim_Shipping
UNION ALL SELECT 'Dim_Return_Reason', COUNT(*) FROM dbo.Dim_Return_Reason
UNION ALL SELECT 'Fact_Sales',        COUNT(*) FROM dbo.Fact_Sales
UNION ALL SELECT 'FKs on Fact_Sales', COUNT(*) FROM sys.foreign_keys WHERE parent_object_id = OBJECT_ID('dbo.Fact_Sales');