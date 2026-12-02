from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from OrderGenerator import generate_orders, ORDERS_FILE, DETAILS_FILE


SERVER = "host.docker.internal"
PORT = 1433
DATABASE = "ECommerce_DWH"
USER = "sa"
PASSWORD = "Ahmed@12345"


def date_key(days_col):
    return (
        "ISNULL(CONVERT(int, CONVERT(char(8), "
        f"DATEADD(day, s.{days_col}, CAST(LEFT(s.Order_Date, 10) AS date)), 112)), -1)"
    )


INSERT_SQL = f"""
INSERT INTO Fact_Sales (
    Order_Detail_ID, Order_ID, Date_Key, Shipped_Date_Key, Estimated_Date_Key,
    Delivered_Date_Key, Customer_Key, Product_Key, Order_Status_Key, Payment_Key,
    Shipping_Key, Return_Reason_Key, Quantity, Unit_Price, Total_Price,
    Quantity_Returned, Refund_Amount, Shipping_Cost_Allocated,
    Delivery_Time_Days, Delay_Days)
SELECT
    s.Order_Detail_ID, s.Order_ID,
    CONVERT(int, REPLACE(LEFT(s.Order_Date, 10), '-', '')),
    {date_key("ship_days")}, {date_key("est_days")}, {date_key("deliv_days")},
    ISNULL(c.Customer_Key, -1), ISNULL(p.Product_Key, -1),
    ISNULL(os.Order_Status_Key, -1), ISNULL(pm.Payment_Key, -1),
    s.Shipping_Key, -1,
    s.Quantity, s.Unit_Price, s.Total_Price,
    0, 0, 0, s.deliv_days, s.delay_days
FROM stg_sales s
OUTER APPLY (SELECT TOP 1 Customer_Key FROM Dim_Customer
             WHERE Customer_ID = s.Customer_ID ORDER BY Customer_Key) c
OUTER APPLY (SELECT TOP 1 Product_Key FROM Dim_Product
             WHERE Product_ID = s.Product_ID ORDER BY Product_Key) p
OUTER APPLY (SELECT TOP 1 Order_Status_Key FROM Dim_Order_Status
             WHERE Order_Status = s.Order_Status ORDER BY Order_Status_Key) os
OUTER APPLY (SELECT TOP 1 Payment_Key FROM Dim_Payment
             WHERE Payment_Method = s.Payment_Method
               AND Payment_Status = s.Payment_Status ORDER BY Payment_Key) pm
"""


def load_to_warehouse():
    rng = np.random.default_rng()
    engine = create_engine(URL.create(
        "mssql+pymssql", username=USER, password=PASSWORD,
        host=SERVER, port=PORT, database=DATABASE,
    ))
    with engine.begin() as conn:
        last = conn.execute(text(
            "SELECT ISNULL(MAX(CAST(SUBSTRING(Order_ID, 4, 10) AS INT)), 1000) FROM Fact_Sales"
        )).scalar()
        last_detail = conn.execute(text(
            "SELECT ISNULL(MAX(Order_Detail_ID), 0) FROM Fact_Sales"
        )).scalar()

        orders = pd.read_csv(ORDERS_FILE, on_bad_lines="skip")
        details = pd.read_csv(DETAILS_FILE, on_bad_lines="skip")
        orders = orders[orders["Order_ID"].astype(str).str.match(r"^ORD\d+$")]
        details = details[details["Order_ID"].astype(str).str.match(r"^ORD\d+$")]
        new_orders = (
            orders[orders["Order_ID"].str[3:].astype(int) > last]
            .drop_duplicates("Order_ID")
            .copy()
        )
        if new_orders.empty:
            print("Nothing new to load.")
            return

        n, idx = len(new_orders), new_orders.index
        status = new_orders["Order_Status"]
        shipped = status.isin(["Shipped", "Delivered"])
        delivered = status.eq("Delivered")
        ship = pd.Series(rng.choice([1, 1, 1, 2], size=n), index=idx)
        est = pd.Series(rng.integers(3, 7, size=n), index=idx)
        delay = pd.Series(rng.choice([0, 0, 0, 1, 2], size=n), index=idx)

        new_orders["ship_days"] = ship.where(shipped).astype("Int64")
        new_orders["est_days"] = est.where(shipped).astype("Int64")
        new_orders["deliv_days"] = (est + delay).where(delivered).astype("Int64")
        new_orders["delay_days"] = delay.where(delivered).astype("Int64")

        ship_dim = pd.read_sql(
            text("SELECT Shipping_Key, Shipping_Status FROM Dim_Shipping WHERE Shipping_Key > 0"),
            conn,
        )

        def pick_shipping(st):
            pool = ship_dim.loc[
                ship_dim["Shipping_Status"].str.lower() == st.lower(), "Shipping_Key"
            ]
            if pool.empty:
                pool = ship_dim["Shipping_Key"]
            return int(rng.choice(pool.to_numpy())) if len(pool) else -1

        new_orders["Shipping_Key"] = [
            pick_shipping(s) if s in ("Shipped", "Delivered") else -1 for s in status
        ]

        stg = (
            details.drop_duplicates("Order_Detail_ID")
            .merge(new_orders, on="Order_ID")
            .sort_values("Order_Detail_ID")
            .reset_index(drop=True)
        )
        stg["Order_Detail_ID"] = last_detail + 1 + stg.index
        stg.to_sql("stg_sales", conn, if_exists="replace", index=False)
        conn.execute(text(INSERT_SQL))

    print(f"Loaded {len(stg)} rows ({len(new_orders)} orders) into Fact_Sales.")


with DAG(
    dag_id="orders_generator",
    start_date=datetime(2026, 12, 1),
    schedule=timedelta(minutes=30),
    catchup=False,
    max_active_runs=1,
) as dag:
    generate = PythonOperator(task_id="generate_orders", python_callable=generate_orders)
    load = PythonOperator(task_id="load_to_warehouse", python_callable=load_to_warehouse)

    generate >> load
