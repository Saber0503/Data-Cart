from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import pandas as pd
from faker import Faker

BASE = Path(__file__).resolve().parent
CUSTOMERS_FILE = BASE / "cleaned_customer_data.csv"
PRODUCTS_FILE = BASE / "products.csv"
ORDERS_FILE = BASE / "orders.csv"
DETAILS_FILE = BASE / "order_details.csv"

NUM_ORDERS = 1000
WEIGHT_SEED = 67
RUN_WINDOW = timedelta(minutes=30)

PAYMENT_METHODS = ["Credit Card", "Vodafone Cash", "Cash on Delivery", "PayPal"]
PAYMENT_METHOD_WEIGHTS = [0.40, 0.20, 0.30, 0.10]


def generate_orders():
    now = datetime.now()
    fake = Faker()
    rng = np.random.default_rng()

    customers = pd.read_csv(CUSTOMERS_FILE, dtype={"Phone_Number": str})
    customers["Signup_Date"] = pd.to_datetime(customers["Signup_Date"])

    products = pd.read_csv(PRODUCTS_FILE)
    products = products.rename(columns={"Product_Id": "product_id", "Price": "price"})
    products = products[products["In_Stock"]].reset_index(drop=True)

    cust_ids = customers["Customer_ID"].to_numpy()
    cust_signup = dict(zip(customers["Customer_ID"], customers["Signup_Date"]))
    prod_ids = products["product_id"].to_numpy()
    prod_price = dict(zip(products["product_id"], products["price"]))

    w_rng = np.random.default_rng(WEIGHT_SEED)
    cust_weights = w_rng.gamma(shape=0.7, size=len(cust_ids))
    cust_weights /= cust_weights.sum()
    prod_weights = 1 / np.sqrt(products["price"].to_numpy())
    prod_weights /= prod_weights.sum()

    def pick_quantity(price):
        if price < 100:
            return int(rng.integers(1, 6))
        if price < 1000:
            return int(rng.integers(1, 3))
        return 1

    def pick_statuses():
        payment = rng.choice(["Paid", "Pending", "Failed"], p=[0.85, 0.08, 0.07])
        if payment == "Failed":
            order = "Cancelled"
        elif payment == "Pending":
            order = rng.choice(["Pending", "Cancelled"], p=[0.9, 0.1])
        else:
            order = rng.choice(["Shipped", "Delivered"], p=[0.2, 0.8])
        return str(payment), str(order)

    last_order = 1000
    if ORDERS_FILE.exists():
        ids = pd.read_csv(ORDERS_FILE, usecols=["Order_ID"], on_bad_lines="skip")["Order_ID"].astype(str)
        nums = pd.to_numeric(ids.str.extract(r"^ORD(\d+)$")[0], errors="coerce")
        last_order = int(nums.max())
    last_detail = 0
    if DETAILS_FILE.exists():
        d = pd.read_csv(DETAILS_FILE, usecols=["Order_Detail_ID"], on_bad_lines="skip")["Order_Detail_ID"]
        last_detail = int(pd.to_numeric(d, errors="coerce").max())

    orders = []
    chosen_customers = rng.choice(cust_ids, size=NUM_ORDERS, p=cust_weights)

    for customer_id in chosen_customers:
        start = max(cust_signup[customer_id].to_pydatetime(), now - RUN_WINDOW)
        order_date = fake.date_time_between(start_date=start, end_date=now)

        n_lines = int(rng.choice([1, 2, 3, 4, 5], p=[0.40, 0.30, 0.15, 0.10, 0.05]))
        items = rng.choice(prod_ids, size=n_lines, replace=False, p=prod_weights)

        lines = []
        for product_id in items:
            unit_price = float(prod_price[product_id])
            qty = pick_quantity(unit_price)
            lines.append({
                "Product_ID": int(product_id),
                "Quantity": qty,
                "Unit_Price": round(unit_price, 2),
                "Total_Price": round(qty * unit_price, 2),
            })

        payment_status, order_status = pick_statuses()
        orders.append({
            "Customer_ID": int(customer_id),
            "Order_Date": order_date,
            "Total_Amount": round(sum(l["Total_Price"] for l in lines), 2),
            "Payment_Method": str(rng.choice(PAYMENT_METHODS, p=PAYMENT_METHOD_WEIGHTS)),
            "Payment_Status": payment_status,
            "Order_Status": order_status,
            "_lines": lines,
        })

    orders.sort(key=lambda o: o["Order_Date"])

    order_rows, detail_rows = [], []
    detail_id = last_detail + 1
    for i, o in enumerate(orders, start=1):
        order_id = f"ORD{last_order + i}"
        for line in o.pop("_lines"):
            detail_rows.append({"Order_Detail_ID": detail_id, "Order_ID": order_id, **line})
            detail_id += 1
        order_rows.append({"Order_ID": order_id, **o})

    orders_df = pd.DataFrame(order_rows)
    details_df = pd.DataFrame(detail_rows)
    orders_df["Order_Date"] = pd.to_datetime(orders_df["Order_Date"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    assert orders_df["Order_ID"].is_unique
    assert orders_df["Customer_ID"].isin(customers["Customer_ID"]).all()
    assert details_df["Product_ID"].isin(products["product_id"]).all()
    totals = details_df.groupby("Order_ID")["Total_Price"].sum().round(2)
    assert np.allclose(
        orders_df.set_index("Order_ID")["Total_Amount"],
        totals.reindex(orders_df["Order_ID"]).to_numpy(),
    )

    orders_df.to_csv(ORDERS_FILE, mode="a", header=not ORDERS_FILE.exists(), index=False)
    details_df.to_csv(DETAILS_FILE, mode="a", header=not DETAILS_FILE.exists(), index=False)

    print(f"Added {len(orders_df)} orders and {len(details_df)} order details.")


if __name__ == "__main__":
    generate_orders()
