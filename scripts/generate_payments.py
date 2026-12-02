import json
import random
import uuid
from datetime import datetime, timedelta

import pandas as pd

random.seed(42)

# Payments are built from the Orders team's orders.csv
orders = pd.read_csv("orders.csv")

STATUS_MAP = {"Paid": "paid", "Pending": "pending", "Failed": "failed"}
MAX_DATE = datetime(2026, 10, 23, 23, 59, 59)

records = []
for i, o in enumerate(orders.itertuples(index=False), start=1):
    order_date = datetime.strptime(o.Order_Date, "%Y-%m-%d %H:%M:%S")

    # Cash on Delivery is paid when the order arrives, other methods right after ordering
    if o.Payment_Method == "Cash on Delivery":
        delay = timedelta(days=random.randint(1, 7), seconds=random.randint(0, 86399))
    else:
        delay = timedelta(seconds=random.randint(10, 1800))
    payment_date = min(order_date + delay, MAX_DATE)

    records.append({
        "payment_id": f"PAY-{i:06d}",
        "order_id": o.Order_ID,
        "payment_method": o.Payment_Method,
        "amount": o.Total_Amount,
        "currency": "USD",
        "payment_status": STATUS_MAP[o.Payment_Status],
        "payment_date": payment_date.strftime("%Y-%m-%d %H:%M:%S"),
        "transaction_id": "TXN-" + uuid.uuid4().hex[:12].upper(),
    })

# Intentional data quality issues (for the cleaning stage)
n = len(records)
for r in random.sample(records, k=n // 50):    # ~2% null payment_method
    r["payment_method"] = None
for r in random.sample(records, k=n // 50):    # ~2% uppercase status
    r["payment_status"] = r["payment_status"].upper()
for r in random.sample(records, k=n // 100):   # ~1% duplicate rows
    records.append(dict(r))
random.shuffle(records)

with open("payments.jsonl", "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"Saved {len(records)} payments to payments.jsonl")