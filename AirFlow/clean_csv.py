import csv
import re
import shutil
from pathlib import Path

BASE = Path(r"C:\Users\ahmed AMR\airflow\dags")
ORDER_ID = re.compile(r"^ORD\d+$")


def read(name):
    src = BASE / name
    shutil.copy(src, src.with_name(name + ".bak"))  # backup
    with open(src, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


def write(name, header, rows):
    with open(BASE / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


o_header, o_rows = read("orders.csv")
d_header, d_rows = read("order_details.csv")

# 1. keep only well-formed rows
orders = [r for r in o_rows if len(r) == 7 and ORDER_ID.match(r[0]) and r[1].isdigit()]
details = [r for r in d_rows if len(r) == 6 and r[0].isdigit() and ORDER_ID.match(r[1])]

# 2. keep only orders that have details, and details that have an order
order_ids = {r[0] for r in orders}
detail_order_ids = {r[1] for r in details}
orders = [r for r in orders if r[0] in detail_order_ids]
details = [r for r in details if r[1] in order_ids]

write("orders.csv", o_header, orders)
write("order_details.csv", d_header, details)

print(f"orders.csv:        removed {len(o_rows) - len(orders)}, kept {len(orders):,}")
print(f"order_details.csv: removed {len(d_rows) - len(details)}, kept {len(details):,}")
print("Backups saved as orders.csv.bak and order_details.csv.bak")