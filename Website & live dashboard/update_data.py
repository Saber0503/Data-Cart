import json, os
from datetime import datetime
import pymssql

HOST = os.environ.get("DB_HOST", "host.docker.internal")
DATABASE = "ECommerce_DWH"
UID = "sa"
PWD = os.environ["DB_PWD"]

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")

KPIS = """
SELECT
  COALESCE(SUM(CAST(Total_Price AS FLOAT)), 0)                                                           AS sales,
  COUNT(DISTINCT Customer_Key)                                                                           AS customers,
  COUNT(DISTINCT CASE WHEN Delivered_Date_Key <> -1 AND Delivered_Date_Key IS NOT NULL THEN Order_ID END) AS delivered,
  COUNT(DISTINCT CASE WHEN Delivered_Date_Key = -1 OR Delivered_Date_Key IS NULL THEN Order_ID END)        AS notDelivered,
  COUNT(DISTINCT Order_ID)                                                                               AS orders,
  COUNT(DISTINCT Product_Key)                                                                            AS products,
  COUNT(*)                                                                                               AS rows
FROM dbo.Fact_Sales
"""

PRODUCTS = """
SELECT COUNT(DISTINCT Product_Key) AS TotalProducts
FROM dbo.Dim_Product
"""

YEAR = """
SELECT
  CAST(Delivered_Date_Key / 10000 AS VARCHAR(4))        AS Order_Year,
  COUNT(DISTINCT Order_ID)                              AS Orders,
  COALESCE(SUM(CAST(Total_Price AS FLOAT)), 0)          AS Sales
FROM dbo.Fact_Sales
WHERE Delivered_Date_Key <> -1
  AND Delivered_Date_Key IS NOT NULL
  AND (Delivered_Date_Key / 10000) BETWEEN 2020 AND 2026
GROUP BY Delivered_Date_Key / 10000
ORDER BY Order_Year
"""

TOP_PRODUCTS_SALES = """
SELECT TOP 5
  p.Product_Name,
  COALESCE(SUM(CAST(f.Total_Price AS FLOAT)), 0)        AS Sales,
  COALESCE(SUM(CAST(f.Quantity AS FLOAT)), 0)           AS Units
FROM dbo.Fact_Sales f
JOIN dbo.Dim_Product p ON p.Product_Key = f.Product_Key
WHERE f.Delivered_Date_Key <> -1
GROUP BY p.Product_Key, p.Product_Name
ORDER BY Sales DESC
"""

MOST_ORDERED = """
SELECT TOP 5
  p.Product_Name,
  COALESCE(SUM(CAST(f.Quantity AS FLOAT)), 0)           AS Quantity
FROM dbo.Fact_Sales f
JOIN dbo.Dim_Product p ON p.Product_Key = f.Product_Key
WHERE f.Delivered_Date_Key <> -1
GROUP BY p.Product_Key, p.Product_Name
ORDER BY Quantity DESC
"""

TOP_CUSTOMERS = """
SELECT TOP 5
  c.Name                                                AS CustomerName,
  COALESCE(SUM(CAST(f.Total_Price AS FLOAT)), 0)        AS Sales
FROM dbo.Fact_Sales f
JOIN dbo.Dim_Customer c ON c.Customer_Key = f.Customer_Key
WHERE f.Order_Status_Key <> 3
GROUP BY c.Customer_Key, c.Name
ORDER BY Sales DESC
"""

def rows(cur, sql):
    cur.execute(sql)
    return [[(float(v) if hasattr(v, "as_integer_ratio") and not isinstance(v, int) else v) for v in r]
            for r in cur.fetchall()]

def rounded(table):
    return [[r[0]] + [round(x) if isinstance(x, (int, float)) else x for x in r[1:]] for r in table]

def main():
    with pymssql.connect(server=HOST, port=1433, user=UID, password=PWD,
                         database=DATABASE, login_timeout=30) as cn:
        cur = cn.cursor()
        cur.execute(KPIS)
        s, cu, de, nd, od, pr, rw = cur.fetchone()
        cur.execute(PRODUCTS)
        prod = cur.fetchone()[0]
        data = {
            "updated": datetime.now().astimezone().isoformat(timespec="seconds"),
            "kpis": {
                "sales": round(s or 0),
                "customers": cu,
                "delivered": de,
                "notDelivered": nd,
                "products": prod if prod is not None else pr,
                "orders": od,
                "rows": rw,
            },
            "tables": {
                "year": rounded(rows(cur, YEAR)),
                "ps":   rounded(rows(cur, TOP_PRODUCTS_SALES)),
                "pq":   rounded(rows(cur, MOST_ORDERED)),
                "cu":   rounded(rows(cur, TOP_CUSTOMERS)),
            },
        }
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, OUT)
    print("Wrote", OUT, "at", data["updated"])

if __name__ == "__main__":
    main()