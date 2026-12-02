"""
Generator for the Shipments (JSON + CSV) and Returns (CSV) sources.

Project : E-Commerce Data Integration & Analytics Pipeline (DEPI, Team 3)

Input   : orders.csv and order_details.csv (from OrderGenerator.py)
Output  : shipments.json  nested JSON, one object per shipment
          shipments.csv   the same shipments, flattened to columns
          returns.csv     one row per returned order line

How the data is tied to the real orders
  * One shipment per order that left the warehouse (Order_Status Shipped or
    Delivered). Cancelled and Pending orders were never shipped, so they have
    no shipment.
  * Shipment status follows the order status: Delivered -> delivered,
    Shipped -> in_transit or out_for_delivery.
  * Shipping cost is a percentage of the order total (6-10% standard,
    10-15% express, 15-22% same day, small carrier/international adjustment),
    so a cheap order never gets an expensive shipment. Same currency as
    orders.Total_Amount.
  * Returns are built from real order lines of delivered orders: the
    product, the quantity and the refund (unit price x quantity returned)
    come from order_details.csv.
  * Every date is after the order date and not later than AS_OF.

Usage:
    python generate_shipments_returns.py --orders orders.csv --details order_details.csv
The seed is fixed, so everyone gets the same files.
"""
import argparse
import copy
import csv
import json
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta

SEED = 42
AS_OF = datetime(2026, 10, 24)      # "today" for the data: nothing happens after it
RETURN_RATE = 0.08                  # share of delivered orders with a return
DIRTY = True                        # plant data-quality issues on purpose
FMT = "%Y-%m-%d %H:%M:%S"           # same timestamp format as orders.csv

random.seed(SEED)

CARRIERS = {"Bosta": 0.30, "Aramex": 0.25, "DHL": 0.15, "FedEx": 0.10,
            "Egypt Post": 0.12, "R2S": 0.08}
CARRIER_MULT = {"Bosta": 1.0, "Aramex": 1.05, "DHL": 1.15, "FedEx": 1.15,
                "Egypt Post": 0.9, "R2S": 0.95}
METHODS = {"standard": 0.65, "express": 0.25, "same_day": 0.10}
RATES = {"standard": (0.06, 0.10), "express": (0.10, 0.15), "same_day": (0.15, 0.22)}
PICKUP_HOURS = {"standard": (12, 48), "express": (3, 24), "same_day": (1, 5)}
TRANSIT_DAYS = {"standard": (2.0, 6.0), "express": (0.8, 2.5), "same_day": (0.1, 0.5)}
PROMISE_HOURS = {"standard": 96, "express": 48, "same_day": 10}
INTL_MULT = 1.2
MIN_COST = 0.10
WAREHOUSES = ["Cairo-WH1", "Giza-WH2", "Alexandria-WH3", "Mansoura-WH4"]
CITIES = [("Cairo", "Egypt", "11511", 0.30), ("Giza", "Egypt", "12611", 0.20),
          ("Alexandria", "Egypt", "21500", 0.15), ("Mansoura", "Egypt", "35511", 0.10),
          ("Tanta", "Egypt", "31511", 0.08), ("Aswan", "Egypt", "81511", 0.07),
          ("Riyadh", "Saudi Arabia", "11564", 0.06), ("Dubai", "UAE", "00000", 0.04)]
REASONS = {"damaged_item": 0.25, "wrong_item": 0.15, "not_as_described": 0.20,
           "size_issue": 0.15, "changed_mind": 0.15, "late_delivery": 0.10}
CONDITIONS = ["new", "opened", "damaged"]


def pick(weights):
    return random.choices(list(weights), weights=list(weights.values()))[0]


def ts(dt):
    return dt.strftime(FMT) if dt else None


def parse(s):
    return datetime.strptime(s, FMT)


def scale(order_dt, dt, f):
    """Shrink the gap between order date and dt by factor f."""
    return order_dt + (dt - order_dt) * f


def unit_weight(product_id):
    """Stable weight (kg) per product, so the same product always weighs the same."""
    return random.Random(f"w{product_id}").uniform(0.05, 1.5)


# --------------------------------------------------------------- load input
def load(orders_path, details_path):
    with open(orders_path, newline="", encoding="utf-8") as f:
        orders = list(csv.DictReader(f))
    lines = defaultdict(list)
    with open(details_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            lines[r["Order_ID"]].append(r)
    return orders, lines


# ---------------------------------------------------------------- shipments
def build_shipments(orders, lines):
    rows = []
    n = 0
    for o in orders:
        if o["Order_Status"] not in ("Shipped", "Delivered"):
            continue
        n += 1
        order_dt = parse(o["Order_Date"])
        total = float(o["Total_Amount"])
        method = pick(METHODS)
        carrier = pick(CARRIERS)
        city, country, postal, _ = random.choices(CITIES, weights=[c[3] for c in CITIES])[0]

        shipped = order_dt + timedelta(hours=random.uniform(*PICKUP_HOURS[method]))
        eta = shipped + timedelta(hours=PROMISE_HOURS[method])
        delivered = None
        if o["Order_Status"] == "Delivered":
            late = random.choice([0, 0, 0, 0.5, 1, 2])           # some parcels arrive late
            delivered = shipped + timedelta(days=random.uniform(*TRANSIT_DAYS[method]) + late)
            if delivered > AS_OF:                                  # recent order: squeeze the timeline
                f = (AS_OF - order_dt) / (delivered - order_dt) * 0.97
                shipped, eta, delivered = (scale(order_dt, x, f) for x in (shipped, eta, delivered))
            status = "delivered"
        else:
            if shipped > AS_OF:
                shipped = scale(order_dt, shipped, (AS_OF - order_dt) / (shipped - order_dt) * 0.5)
                eta = shipped + timedelta(hours=PROMISE_HOURS[method])
            status = random.choices(["in_transit", "out_for_delivery"], weights=[80, 20])[0]

        weight = round(sum(int(l["Quantity"]) * unit_weight(l["Product_ID"])
                           for l in lines[o["Order_ID"]]), 2)
        cost = total * random.uniform(*RATES[method]) * CARRIER_MULT[carrier]
        if country != "Egypt":
            cost *= INTL_MULT
        cost = round(max(MIN_COST, cost), 2)

        created = order_dt + (shipped - order_dt) * 0.5
        updated = delivered or min(AS_OF, shipped + timedelta(hours=random.uniform(1, 24)))
        rows.append({
            "shipment_id": f"SHP-{100000 + n}",
            "order_id": o["Order_ID"],
            "carrier": carrier,
            "tracking_number": f"TRK{random.randint(10**9, 10**10 - 1)}",
            "shipping_method": method,
            "shipping_status": status,
            "origin_warehouse": random.choice(WAREHOUSES),
            "destination": {"city": city, "country": country, "postal_code": postal},
            "weight_kg": weight,
            "shipping_cost": cost,
            "shipped_date": ts(shipped),
            "estimated_delivery_date": ts(eta),
            "delivered_date": ts(delivered),
            "created_at": ts(created),
            "updated_at": ts(updated),
        })
    return rows


# ------------------------------------------------------------------ returns
def build_returns(shipments, orders, lines):
    pay = {o["Order_ID"]: o["Payment_Method"] for o in orders}
    delivered = [s for s in shipments if s["shipping_status"] == "delivered"]
    rows = []
    n = 0
    for s in random.sample(delivered, int(len(delivered) * RETURN_RATE)):
        d = parse(s["delivered_date"])
        room = (AS_OF - d).total_seconds() / 86400
        if room < 1.5:                                  # delivered too recently to be returned
            continue
        line = random.choice(lines[s["order_id"]])
        qty = random.randint(1, int(line["Quantity"]))
        req = d + timedelta(days=random.uniform(1, min(14, room - 0.2)))
        status = random.choices(["requested", "approved", "received", "refunded", "rejected"],
                                weights=[8, 12, 15, 55, 10])[0]
        received = req + timedelta(days=random.uniform(2, 7))
        if status in ("received", "refunded") and received > AS_OF:
            status, received = "approved", None            # not back at the warehouse yet
        if status not in ("received", "refunded"):
            received = None
        refund = round(float(line["Unit_Price"]) * qty, 2) if status == "refunded" else None
        if refund is None:
            method = None
        elif pay[s["order_id"]] == "Cash on Delivery":
            method = random.choice(["store_credit", "bank_transfer"])
        else:
            method = random.choices(["original_payment", "store_credit"], weights=[85, 15])[0]
        n += 1
        rows.append({
            "return_id": f"RET-{500000 + n}",
            "order_id": s["order_id"],
            "order_detail_id": int(line["Order_Detail_ID"]),
            "product_id": int(line["Product_ID"]),
            "shipment_id": s["shipment_id"],
            "quantity_returned": qty,
            "return_reason": pick(REASONS),
            "item_condition": random.choice(CONDITIONS),
            "return_status": status,
            "return_requested_date": ts(req),
            "return_received_date": ts(received),
            "refund_amount": refund,
            "refund_method": method,
            "created_at": ts(req),
            "updated_at": ts(received or min(AS_OF, req + timedelta(hours=random.uniform(1, 48)))),
        })
    return rows


# ---------------------------------------------------------- planted issues
def dirty_shipments(rows):
    n = len(rows)
    rows += [copy.deepcopy(r) for r in random.sample(rows, int(n * 0.03))]   # duplicates
    for r in rows:
        x = random.random()
        if x < 0.06:
            r["carrier"] = r["carrier"].upper()
        elif x < 0.10:
            r["carrier"] = " " + r["carrier"].lower() + " "
        elif x < 0.12 and r["carrier"] == "DHL":
            r["carrier"] = "DHL Express"
        if random.random() < 0.05:
            r["shipping_status"] = r["shipping_status"].title().replace("_", " ")
        if random.random() < 0.08:
            dt = parse(r["shipped_date"])
            r["shipped_date"] = random.choice([dt.strftime("%d/%m/%Y"),
                                               dt.strftime("%Y/%m/%d %H:%M"),
                                               dt.strftime("%b %d, %Y")])
        if random.random() < 0.04:
            r["weight_kg"] = None
        if random.random() < 0.03:
            r["destination"]["postal_code"] = ""
        if random.random() < 0.02:
            r["tracking_number"] = None
        if random.random() < 0.02:
            r["destination"]["city"] = None
        if random.random() < 0.01 and r["weight_kg"]:
            r["weight_kg"] = -abs(r["weight_kg"])
        if random.random() < 0.01:
            r["shipping_cost"] = str(r["shipping_cost"])           # number stored as text
    random.shuffle(rows)
    return rows


def dirty_returns(rows):
    n = len(rows)
    rows += [copy.deepcopy(r) for r in random.sample(rows, max(1, int(n * 0.04)))]
    for r in rows:
        if random.random() < 0.06:
            r["return_reason"] = r["return_reason"].replace("_", " ").title()
        if random.random() < 0.05:
            r["return_status"] = r["return_status"].upper()
        if random.random() < 0.08:
            dt = parse(r["return_requested_date"])
            r["return_requested_date"] = random.choice([dt.strftime("%d-%m-%Y"),
                                                        dt.strftime("%m/%d/%Y")])
        if random.random() < 0.05:
            r["item_condition"] = None
        if random.random() < 0.03:
            r["return_reason"] = None
        if random.random() < 0.02:
            r["shipment_id"] = None
        if random.random() < 0.02:
            r["quantity_returned"] = 0                              # invalid quantity
        if random.random() < 0.02 and r["refund_amount"]:
            r["refund_amount"] = f"${r['refund_amount']}"           # currency symbol in number
    random.shuffle(rows)
    return rows


SHIP_COLS = ["shipment_id", "order_id", "carrier", "tracking_number", "shipping_method",
             "shipping_status", "origin_warehouse", "destination_city", "destination_country",
             "destination_postal_code", "weight_kg", "shipping_cost", "shipped_date",
             "estimated_delivery_date", "delivered_date", "created_at", "updated_at"]


def flatten(x):
    row = {k: v for k, v in x.items() if k != "destination"}
    row["destination_city"] = x["destination"]["city"]
    row["destination_country"] = x["destination"]["country"]
    row["destination_postal_code"] = x["destination"]["postal_code"]
    return {k: row[k] for k in SHIP_COLS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orders", default="orders.csv")
    ap.add_argument("--details", default="order_details.csv")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()

    orders, lines = load(a.orders, a.details)
    shipments = build_shipments(orders, lines)
    returns = build_returns(shipments, orders, lines)
    if DIRTY:
        shipments = dirty_shipments(shipments)
        returns = dirty_returns(returns)

    with open(os.path.join(a.out, "shipments.json"), "w", encoding="utf-8") as f:
        json.dump(shipments, f, indent=1, ensure_ascii=False)
    with open(os.path.join(a.out, "shipments.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SHIP_COLS)
        w.writeheader()
        w.writerows(flatten(x) for x in shipments)
    with open(os.path.join(a.out, "returns.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(returns[0].keys()))
        w.writeheader()
        w.writerows(returns)

    print(f"orders read        : {len(orders):,}")
    print(f"shipments.json/csv : {len(shipments):,} records")
    print(f"returns.csv        : {len(returns):,} rows")


if __name__ == "__main__":
    main()

# ==========================================
# 2. Standardize column names
# ==========================================
def normalize_columns(df):
    df = df.copy()
    df.columns = [
        re.sub(
            r"_+",
            "_",
            re.sub(r"[^a-z0-9]+", "_", col.strip().lower())
        ).strip("_")
        for col in df.columns
    ]
    return df


customers = normalize_columns(customers)
orders = normalize_columns(orders)
shipments = normalize_columns(shipments)


# ==========================================
# 3. Validate required columns
# ==========================================
required_customers = {"customer_id", "city", "country"}
required_orders = {"order_id", "customer_id"}
required_shipments = {
    "shipment_id",
    "order_id",
    "carrier",
    "origin_warehouse",
    "destination_city",
    "destination_country",
}

if not required_customers.issubset(customers.columns):
    raise ValueError(
        f"Missing customer columns: {required_customers - set(customers.columns)}"
    )

if not required_orders.issubset(orders.columns):
    raise ValueError(
        f"Missing order columns: {required_orders - set(orders.columns)}"
    )

if not required_shipments.issubset(shipments.columns):
    raise ValueError(
        f"Missing shipment columns: {required_shipments - set(shipments.columns)}"
    )


# ==========================================
# 4. Clean IDs
# ==========================================
for df, columns in [
    (customers, ["customer_id"]),
    (orders, ["customer_id", "order_id"]),
    (shipments, ["order_id", "shipment_id"]),
]:
    for col in columns:
        df[col] = df[col].str.strip()


# ==========================================
# 5. Map orders to customers
# ==========================================
order_customer = orders[["order_id", "customer_id"]].drop_duplicates()

conflicts = order_customer.groupby("order_id")["customer_id"].nunique()
if (conflicts > 1).any():
    raise ValueError("Some orders are linked to multiple customers.")

order_customer = order_customer.drop_duplicates("order_id")


# ==========================================
# 6. Prepare customer destinations
# ==========================================
customer_lookup = customers[["customer_id", "city", "country"]].rename(
    columns={
        "city": "customer_city",
        "country": "customer_country",
    }
)

if customer_lookup["customer_id"].duplicated().any():
    raise ValueError("Duplicate customer IDs found in cleaned_customer_data.csv.")


# ==========================================
# 7. Link shipments to customers
# ==========================================
shipments = shipments.merge(
    order_customer,
    on="order_id",
    how="left",
    validate="many_to_one",
)

shipments = shipments.merge(
    customer_lookup,
    on="customer_id",
    how="left",
    validate="many_to_one",
)

matched = shipments["customer_city"].notna() & shipments["customer_country"].notna()

print("Total shipments:", len(shipments))
print("Matched shipments:", int(matched.sum()))
print("Unmatched shipments:", int((~matched).sum()))

if not matched.all():
    raise ValueError(
        "Some shipments could not be matched to customers. "
        "Check the order IDs and customer IDs before continuing."
    )


# ==========================================
# 8. Update shipping destinations
# ==========================================
shipments.loc[matched, "destination_city"] = shipments.loc[matched, "customer_city"]
shipments.loc[matched, "destination_country"] = shipments.loc[
    matched, "customer_country"
]


# ==========================================
# 9. Assign Indian carriers and warehouses
# ==========================================
rng = np.random.default_rng(42)

indian_carriers = ["Delhivery", "Blue Dart", "DTDC", "India Post"]
indian_warehouse_cities = [
    "Delhi",
    "Mumbai",
    "Bengaluru",
    "Hyderabad",
    "Chennai",
]

shipments["carrier"] = rng.choice(indian_carriers, size=len(shipments))
shipments["origin_warehouse"] = (
    rng.choice(indian_warehouse_cities, size=len(shipments)) + " Fulfillment Center"
)


# ==========================================
# 10. Handle destination postal codes & remove temporary columns
# ==========================================
if "destination_postal_code" in shipments.columns:
    shipments["destination_postal_code"] = pd.NA

shipments.drop(
    columns=["customer_id", "customer_city", "customer_country"],
    inplace=True,
)


# ==========================================
# 11. Save initial updated shipments & display summary
# ==========================================
shipments.to_csv("shipments_india.csv", index=False, encoding="utf-8-sig")

print("\nUpdated shipments saved successfully!")
print("Output file: shipments_india.csv")
print("\nDestination countries:")
print(shipments["destination_country"].value_counts())
print("\nAssigned carriers:")
print(shipments["carrier"].value_counts())
print("\nSample results:")
print(shipments.head())


# ==========================================
# 12. Drop unnecessary columns
# ==========================================
shipments = shipments.drop(
    columns=["weight_kg", "destination_postal_code"],
    errors="ignore",
)

shipments.to_csv("shipments_india.csv", index=False, encoding="utf-8-sig")
print("Columns dropped successfully!")
print(shipments.columns.tolist())


# ==========================================
# 13. Audit / Check shipments requiring review
# ==========================================
shipments_check = shipments.copy()

date_columns = [
    "shipped_date",
    "estimated_delivery_date",
    "delivered_date",
    "created_at",
    "updated_at",
]

for col in date_columns:
    shipments_check[col] = pd.to_datetime(shipments_check[col], errors="coerce")

shipments_check["shipping_status"] = (
    shipments_check["shipping_status"].astype("string").str.strip().str.lower()
)

today = pd.Timestamp.today().normalize()

shipments_check["days_since_shipped"] = (
    today - shipments_check["shipped_date"]
).dt.days

in_transit = shipments_check["shipping_status"].eq("in_transit")
delivered = shipments_check["shipping_status"].eq("delivered")

overdue = shipments_check["estimated_delivery_date"].notna() & (
    shipments_check["estimated_delivery_date"] < today
)
too_old = shipments_check["days_since_shipped"] > 14
missing_delivery_date = delivered & shipments_check["delivered_date"].isna()
invalid_delivery_dates = (
    shipments_check["delivered_date"].notna()
    & shipments_check["shipped_date"].notna()
    & (shipments_check["delivered_date"] < shipments_check["shipped_date"])
)
unknown_city = (
    shipments_check["destination_city"]
    .astype("string")
    .str.strip()
    .str.lower()
    .isin(["unknown", "n/a", "na", ""])
)

review_mask = (
    (in_transit & (overdue | too_old))
    | missing_delivery_date
    | invalid_delivery_dates
    | unknown_city
)

shipments_to_review = shipments_check.loc[
    review_mask,
    [
        "shipment_id",
        "shipping_status",
        "destination_city",
        "shipped_date",
        "estimated_delivery_date",
        "delivered_date",
        "days_since_shipped",
    ],
].copy()

print("Total shipments:", len(shipments_check))
print("Shipments requiring review:", len(shipments_to_review))
print(shipments_to_review.head(20))


# ==========================================
# 14. Clean destinations, dates, and overdue statuses
# ==========================================
order_customers = orders[["order_id", "customer_id"]].drop_duplicates("order_id")
customer_locations = customers[["customer_id", "city", "country"]].drop_duplicates(
    "customer_id"
)

order_locations = order_customers.merge(
    customer_locations,
    on="customer_id",
    how="left",
    validate="many_to_one",
)

city_lookup = order_locations.set_index("order_id")["city"]
country_lookup = order_locations.set_index("order_id")["country"]

shipments["destination_city"] = shipments["order_id"].map(city_lookup)
shipments["destination_country"] = shipments["order_id"].map(country_lookup)

bad_city = shipments["destination_city"].isna() | shipments[
    "destination_city"
].astype("string").str.strip().str.lower().isin(
    ["unknown", "n/a", "na", "none", ""]
)

indian_cities = [
    "Delhi",
    "Mumbai",
    "Bengaluru",
    "Hyderabad",
    "Chennai",
    "Kolkata",
    "Pune",
    "Ahmedabad",
]

rng = np.random.default_rng(42)
shipments.loc[bad_city, "destination_city"] = rng.choice(
    indian_cities,
    size=int(bad_city.sum()),
)

for col in date_columns:
    shipments[col] = pd.to_datetime(shipments[col], errors="coerce")

missing_shipped = shipments["shipped_date"].isna()
shipments.loc[missing_shipped, "shipped_date"] = shipments.loc[
    missing_shipped, "created_at"
]

missing_estimate = (
    shipments["estimated_delivery_date"].isna() & shipments["shipped_date"].notna()
)
shipments.loc[missing_estimate, "estimated_delivery_date"] = (
    shipments.loc[missing_estimate, "shipped_date"] + pd.Timedelta(days=3)
)

bad_estimate = (
    shipments["estimated_delivery_date"].notna()
    & shipments["shipped_date"].notna()
    & (shipments["estimated_delivery_date"] < shipments["shipped_date"])
)
shipments.loc[bad_estimate, "estimated_delivery_date"] = (
    shipments.loc[bad_estimate, "shipped_date"] + pd.Timedelta(days=3)
)

shipments["shipping_status"] = (
    shipments["shipping_status"].astype("string").str.strip().str.lower()
)

overdue = (
    shipments["shipping_status"].isin(["in_transit", "out for delivery"])
    & shipments["estimated_delivery_date"].notna()
    & (shipments["estimated_delivery_date"] < today)
)
shipments.loc[overdue, "shipping_status"] = "delayed"

shipments.to_csv("shipments_india.csv", index=False, encoding="utf-8-sig")

print("Shipments:", len(shipments))
print("Unknown cities:", shipments["destination_city"].isna().sum())
print("In transit:", shipments["shipping_status"].eq("in_transit").sum())
print("Delayed:", shipments["shipping_status"].eq("delayed").sum())
print("Saved: shipments_cleaned_india.csv")


# ==========================================
# 15. Calculate days_since_shipped & delivery_time
# ==========================================
shipments["days_since_shipped"] = (
    today - pd.to_datetime(shipments["shipped_date"]).dt.normalize()
).dt.days

shipments["delivery_time"] = (
    pd.to_datetime(shipments["delivered_date"], errors="coerce")
    - pd.to_datetime(shipments["shipped_date"], errors="coerce")
).dt.days

print(
    shipments.groupby("shipping_status")["delivery_time"].apply(
        lambda x: x.isna().sum()
    )
)

shipments.to_csv("shipments_india.csv", index=False, encoding="utf-8-sig")
print("Shipments data saved successfully!")


# ==========================================
# 16. Final deduplication, standardization, and export
# ==========================================
shipments_cleaned = shipments.copy()
original_rows = len(shipments_cleaned)

for col in ["shipment_id", "order_id"]:
    if col in shipments_cleaned.columns:
        shipments_cleaned[col] = shipments_cleaned[col].astype("string").str.strip()

for col in date_columns:
    if col in shipments_cleaned.columns:
        shipments_cleaned[col] = pd.to_datetime(
            shipments_cleaned[col], errors="coerce"
        )

exact_duplicates_removed = shipments_cleaned.duplicated().sum()
shipments_cleaned = shipments_cleaned.drop_duplicates()

rows_before_id_dedup = len(shipments_cleaned)

if "updated_at" in shipments_cleaned.columns:
    shipments_cleaned = shipments_cleaned.sort_values(
        "updated_at",
        na_position="first",
        kind="stable",
    )

has_id = shipments_cleaned["shipment_id"].notna()
shipments_with_id = shipments_cleaned.loc[has_id].drop_duplicates(
    subset=["shipment_id"],
    keep="last",
)
shipments_without_id = shipments_cleaned.loc[~has_id]

shipments_cleaned = pd.concat(
    [shipments_with_id, shipments_without_id]
).reset_index(drop=True)

duplicate_shipments_removed = rows_before_id_dedup - len(shipments_cleaned)

if "destination_city" in shipments_cleaned.columns:
    cities = shipments_cleaned["destination_city"].astype("string").str.strip()
    bengaluru_mask = cities.str.casefold().eq("bengaluru").fillna(False)
    cities.loc[bengaluru_mask] = "Bangalore"
    shipments_cleaned["destination_city"] = cities

if "shipping_status" in shipments_cleaned.columns:
    shipments_cleaned["shipping_status"] = (
        shipments_cleaned["shipping_status"]
        .astype("string")
        .str.strip()
        .str.lower()
        .str.replace(r"[\s-]+", "_", regex=True)
    )

shipments_cleaned["delivery_time"] = (
    shipments_cleaned["delivered_date"] - shipments_cleaned["shipped_date"]
).dt.days

if "days_since_shipped" in shipments_cleaned.columns:
    shipments_cleaned = shipments_cleaned.drop(columns=["days_since_shipped"])

output_file = "shipments_india.csv"
shipments_cleaned.to_csv(output_file, index=False, encoding="utf-8-sig")

print("Cleaning completed successfully!")
print(f"Original rows: {original_rows}")
print(f"Final rows: {len(shipments_cleaned)}")
print(f"Exact duplicate rows removed: {exact_duplicates_removed}")
print(f"Duplicate shipment records removed: {duplicate_shipments_removed}")
print(f"Missing tracking numbers: {shipments_cleaned['tracking_number'].isna().sum()}")
print(f"Missing delivery times: {shipments_cleaned['delivery_time'].isna().sum()}")
print(f"Saved file: {output_file}")
