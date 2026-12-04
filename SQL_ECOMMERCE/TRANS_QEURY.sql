
ALTER AUTHORIZATION ON DATABASE::ECOMMERCE_STAGING1 TO sa;
-- BAK DATA
CREATE SCHEMA bak;
GO
USE ECommerce_Staging1
DECLARE @sql NVARCHAR(MAX) = '';
SELECT @sql += 'SELECT * INTO bak.' + QUOTENAME(name) + ' FROM dbo.' + QUOTENAME(name) + '; '
FROM sys.tables
WHERE schema_id = SCHEMA_ID('dbo');
EXEC sp_executesql @sql;



-- NULL RATING 
SELECT Rating, COUNT(*) AS cnt
FROM dbo.Products
WHERE Rating IS NULL OR Rating NOT BETWEEN 1 AND 5
GROUP BY Rating;

UPDATE dbo.Products
SET Rating = NULL
WHERE Rating NOT BETWEEN 1 AND 5;

SELECT COUNT(*) AS null_ratings FROM dbo.Products WHERE Rating IS NULL;




---- FAKE DELIVERED_DAE
SELECT COUNT(*) AS fake_dates
FROM dbo.Shipments
WHERE TRY_CONVERT(DATE, delivered_date) < '1900-01-01';

ALTER TABLE dbo.Shipments ALTER COLUMN delivered_date DATETIME NULL;
ALTER TABLE dbo.Shipments ALTER COLUMN delivery_time  REAL     NULL;

UPDATE dbo.Shipments
SET delivered_date = NULL
WHERE TRY_CONVERT(DATE, delivered_date) < '1900-01-01';
SELECT COUNT(*) AS null_delivered FROM dbo.Shipments WHERE delivered_date IS NULL;



--- DIFF IN TOTAL AMOUNT
WITH OrderLineTotals AS (
    SELECT
        Order_ID,
        SUM(CAST(Total_Price AS DECIMAL(18,2))) AS Calc_Order_Total
    FROM dbo.Order_Details
    GROUP BY Order_ID
)
UPDATE o
SET o.Total_Amount = ISNULL(olt.Calc_Order_Total, 0)
FROM dbo.Orders o
LEFT JOIN OrderLineTotals olt
    ON o.Order_ID = olt.Order_ID
WHERE o.Total_Amount <> ISNULL(olt.Calc_Order_Total, 0);


--NOTVAILD REFUND
DELETE FROM dbo.Returns
WHERE quantity_returned <= 0;

SELECT COUNT(*) AS remaining_returns
FROM dbo.Returns;

SELECT
    COUNT(*) AS null_shipment_cnt,
    SUM(CASE WHEN quantity_returned > 0 THEN 1 ELSE 0 END) AS positive_qty_cnt,
    SUM(ISNULL(refund_amount, 0)) AS total_refund_amount
FROM dbo.Returns
WHERE shipment_id IS NULL;


DELETE FROM dbo.Returns
WHERE shipment_id IS NULL;

SELECT
    COUNT(*) AS cnt_1899,
    SUM(CASE WHEN quantity_returned > 0 THEN 1 ELSE 0 END) AS pos_qty_cnt,
    SUM(ISNULL(refund_amount, 0)) AS total_refund
FROM dbo.Returns
WHERE YEAR(return_received_date) = 1899; 

DELETE FROM dbo.Returns
WHERE YEAR(return_received_date) = 1899;

UPDATE dbo.Returns
SET return_status = LOWER(LTRIM(RTRIM(return_status)))
WHERE return_status IS NOT NULL;

UPDATE ECommerce_Staging1.dbo.Returns
SET
    item_condition = COALESCE(NULLIF(LTRIM(RTRIM(item_condition)), ''), 'unknown'),
    refund_method  = COALESCE(NULLIF(LTRIM(RTRIM(refund_method)), ''), 'unknown'),
    return_reason  = COALESCE(NULLIF(LTRIM(RTRIM(return_reason)), ''), 'unknown');



--UNKOWN PAYMENT METHOD
UPDATE ECommerce_Staging1.dbo.Payments
SET payment_method = 'Unknown'
WHERE payment_method IS NULL
   OR LTRIM(RTRIM(payment_method)) = '';


-- UNKOWN TRACKING NUMBER
   UPDATE ECommerce_Staging1.dbo.Shipments
SET tracking_number = 'Unknown'
WHERE LTRIM(RTRIM(CAST(tracking_number AS NVARCHAR(MAX)))) = '';




-- REAPTED CATEGORY


SELECT DISTINCT s.category_name
FROM dbo.Category_Summary s
LEFT JOIN dbo.Categories_Filtered f
    ON s.category_name = f.category_name
WHERE f.category_name IS NULL;

SELECT
    (SELECT COUNT(DISTINCT category_name) FROM dbo.Category_Summary) AS summary_cats,
    (SELECT COUNT(DISTINCT category_name) FROM dbo.Categories_Filtered) AS filtered_cats,
    (SELECT COUNT(DISTINCT s.category_name)
     FROM dbo.Category_Summary s
     JOIN dbo.Categories_Filtered f
       ON LOWER(LTRIM(RTRIM(s.category_name))) = LOWER(LTRIM(RTRIM(f.category_name)))) AS matched_after_clean;

BEGIN TRAN;

DELETE s
FROM dbo.Category_Summary s
WHERE NOT EXISTS (
    SELECT 1
    FROM dbo.Categories_Filtered f
    WHERE LOWER(LTRIM(RTRIM(s.category_name))) = LOWER(LTRIM(RTRIM(f.category_name)))
);




ALTER TABLE dbo.Category_Summary
ADD CONSTRAINT FK_Category_Summary_Categories_Filtered
FOREIGN KEY (category_name)
REFERENCES dbo.Categories_Filtered (category_name);












SELECT * FROM Products
SELECT * FROM Order_Details
SELECT * FROM Shipments
SELECT * FROM Returns
select* from Customers
select *from Categories_Filtered
select * from Category_Summary
select * from Payments



SELECT TOP 20
    od.Order_ID,
    od.Order_Detail_ID,
    od.Total_Price,
    s.shipping_cost,
    s.shipping_cost * od.Total_Price
      / NULLIF(SUM(od.Total_Price) OVER (PARTITION BY od.Order_ID), 0) AS Shipping_Cost_Allocated
FROM dbo.Order_Details od
LEFT JOIN dbo.Shipments s ON s.order_id = od.Order_ID
WHERE s.shipping_cost IS NOT NULL
ORDER BY od.Order_ID;


SELECT COUNT(*) AS zero_shipping_cost
FROM dbo.Shipments
WHERE shipping_cost = 0;


SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'dbo'
  AND COLUMN_NAME IN ('shipping_cost', 'Unit_Price', 'Total_Price', 'Total_Amount', 'amount', 'Price', 'Original_Price');

--PAYMENT CONFLICT
  select * from payments where Order_ID ='ORD1003'
  select * from Orders where Order_ID ='ORD1003'
  SELECT * FROM Shipments WHERE Order_ID ='ORD13'


SELECT 'Orders.Total_Amount' AS src, SUM(Total_Amount) AS val FROM dbo.Orders        WHERE Order_ID = 'ORD1123'
UNION ALL SELECT 'Details sum',  SUM(Total_Price)  FROM dbo.Order_Details WHERE Order_ID = 'ORD1123'
UNION ALL SELECT 'Payment',      SUM(amount)       FROM dbo.Payments      WHERE order_id = 'ORD1123'
UNION ALL SELECT 'Shipping',     SUM(shipping_cost) FROM dbo.Shipments    WHERE order_id = 'ORD1123';

SELECT o.Total_Amount - p.amount AS diff, COUNT(*) AS orders_count
FROM dbo.Orders o
JOIN dbo.Payments p ON p.order_id = o.Order_ID
GROUP BY o.Total_Amount - p.amount
ORDER BY diff;


BEGIN TRAN;

UPDATE p
SET p.amount = o.Total_Amount + ISNULL(s.shipping_cost, 0)
FROM dbo.Payments p
JOIN dbo.Orders o        ON o.Order_ID = p.order_id
LEFT JOIN dbo.Shipments s ON s.order_id = p.order_id;

SELECT COUNT(*) AS mismatches
FROM dbo.Payments p
JOIN dbo.Orders o        ON o.Order_ID = p.order_id
LEFT JOIN dbo.Shipments s ON s.order_id = p.order_id
WHERE p.amount <> o.Total_Amount + ISNULL(s.shipping_cost, 0);

COMMIT;







