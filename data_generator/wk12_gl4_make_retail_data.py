"""wk12_gl4_make_retail_data.py — a SIMULATED retail dataset for GL4 (CA4), different for every team.

DBAD 4000 · Week 12 · GL4 starter (optional). Standard library only: nothing to install.

How to run it without a terminal:
  * VS Code: open this file, edit the SETTINGS block below, click the Run ▶ button (top right).
  * Google Colab: upload this file, then run a cell containing:  %run wk12_gl4_make_retail_data.py
It writes five CSV files into a folder named gl4_data next to this file (in Colab: in the Files pane).

What you get (with the default settings, about 2,100 sales lines):
  stores.csv      one row per store, with its region
  products.csv    one row per product, with category, supplier, cost and list price
  customers.csv   one row per customer, with city and loyalty tier      (messy on purpose)
  sales.csv       one row per item line on a receipt                    (messy on purpose)
  inventory.csv   one row per product per store per Monday: stock on hand, reorder point, units restocked

The data is deliberately imperfect, as real extracts are, so your ETL has something to fix and document:
  * some sales lines were exported twice (the same sale_line_id appears twice);
  * product codes sometimes carry stray spaces or lower case ("p-012 " instead of "P-012");
  * customer cities are typed inconsistently ("calgary", "CALGARY ", "Calgary");
  * a few loyalty tiers are blank;
  * returns are sales lines with a negative quantity.
Find them, fix them, and log each fix in your report's transformation table (CA4 instruction 6).

Say in your README that the data was simulated with this script and which settings you used.
This file is a course starter, not your ETL: your transformations, schema and analysis must be your own.
"""
import csv
import datetime as dt
import os
import random

# ----------------------------------------------------------------- SETTINGS: edit these for your scenario
TEAM_NUMBER = 8                      # use your group number: it makes your data different from every other team's
COMPANY = "Prairie Pantry Grocers"   # your retail company's name
STORES = [                           # (store code, store name, region)
    ("S1", "Downtown", "Central"),
    ("S2", "Northgate", "North"),
    ("S3", "Riverside", "South"),
    ("S4", "Westhills", "West"),
]
CATEGORIES = {                       # category -> example product names (add your own)
    "Produce": ["Apples 1 kg", "Bananas", "Carrots 2 lb", "Spinach", "Avocados"],
    "Dairy": ["Milk 2 L", "Cheddar 400 g", "Yogurt 650 g", "Butter 454 g"],
    "Bakery": ["Sourdough loaf", "Bagels 6", "Croissants 4"],
    "Pantry": ["Rice 2 kg", "Pasta 900 g", "Olive oil 1 L", "Coffee 340 g", "Oats 1 kg"],
    "Household": ["Dish soap", "Paper towels 6", "Laundry pods 30"],
}
CITIES = ["Calgary", "Airdrie", "Cochrane", "Okotoks", "Chestermere"]
N_CUSTOMERS = 300
FIRST_DAY = dt.date(2026, 1, 5)      # a Monday
N_WEEKS = 12
RECEIPTS_PER_STORE_PER_DAY = (1, 4)  # min and max receipts each store records each day
# ----------------------------------------------------------------------------------------------------------

rng = random.Random(1200 + TEAM_NUMBER)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else ".", "gl4_data")
os.makedirs(OUT, exist_ok=True)

FIRST = ["Alex", "Sam", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn", "Drew", "Parker"]
LAST = ["Nguyen", "Smith", "Patel", "Martin", "Lee", "Brown", "Wilson", "Singh", "Tremblay", "Roy", "Chen", "Clark"]
SUPPLIERS = ["Foothills Supply", "Bow Valley Foods", "Chinook Wholesale", "Rocky View Distributors"]


def write(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"  {name:<15} {len(rows):>6} rows")


# products
products = []
k = 0
for cat, names in CATEGORIES.items():
    for n in names:
        k += 1
        cost = round(rng.uniform(1.5, 18.0), 2)
        products.append((f"P-{k:03d}", n, cat, rng.choice(SUPPLIERS), cost, round(cost * rng.uniform(1.25, 1.8), 2)))

# customers (messy cities, some blank tiers)
customers = []
for c in range(1, N_CUSTOMERS + 1):
    city = rng.choice(CITIES)
    r = rng.random()
    if r < 0.15:
        city = city.lower()
    elif r < 0.25:
        city = city.upper() + " "
    tier = rng.choice(["Bronze", "Silver", "Gold"]) if rng.random() > 0.06 else ""
    joined = FIRST_DAY - dt.timedelta(days=rng.randint(30, 900))
    customers.append((c, rng.choice(FIRST), rng.choice(LAST), city, tier, joined.isoformat()))

# sales: receipts with 1-4 lines; a few returns; some lines exported twice; messy product codes
sales, line_id, receipt = [], 0, 0
for d in range(N_WEEKS * 7):
    day = FIRST_DAY + dt.timedelta(days=d)
    for code, _, _ in STORES:
        for _ in range(rng.randint(*RECEIPTS_PER_STORE_PER_DAY)):
            receipt += 1
            cust = rng.randint(1, N_CUSTOMERS)
            for p in rng.sample(products, rng.randint(1, 4)):
                line_id += 1
                qty = rng.choice([1, 1, 1, 2, 2, 3])
                if rng.random() < 0.03:
                    qty = -1                        # a return
                pcode = p[0]
                if rng.random() < 0.05:
                    pcode = pcode.lower() + " "     # messy code
                sales.append((line_id, day.isoformat(), code, receipt, cust, pcode, qty, p[5]))
dups = rng.sample(sales, max(5, len(sales) // 50))  # about 2% exported twice
sales += dups

# inventory: weekly Monday snapshots per store per product
inventory = []
for wk in range(N_WEEKS):
    snap = FIRST_DAY + dt.timedelta(weeks=wk)
    for code, _, _ in STORES:
        for p in products:
            reorder = rng.randint(8, 20)
            on_hand = rng.randint(0, 60)
            restocked = rng.choice([0, 0, 0, 24, 36]) if on_hand < reorder else 0
            inventory.append((snap.isoformat(), code, p[0], on_hand, reorder, restocked))

print(f"{COMPANY} — simulated GL4 data, team {TEAM_NUMBER} (folder: {OUT})")
write("stores.csv", ["store_code", "store_name", "region"], STORES)
write("products.csv", ["product_code", "product_name", "category", "supplier", "unit_cost", "list_price"], products)
write("customers.csv", ["customer_id", "first_name", "last_name", "city", "loyalty_tier", "joined_date"], customers)
write("sales.csv", ["sale_line_id", "sale_date", "store_code", "receipt_no", "customer_id", "product_code",
                    "quantity", "unit_price"], sales)
write("inventory.csv", ["snapshot_date", "store_code", "product_code", "on_hand", "reorder_point",
                        "units_restocked"], inventory)
print("Done. Log every fix you make in your report's transformation table.")
