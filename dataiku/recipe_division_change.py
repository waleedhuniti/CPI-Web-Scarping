"""Dataiku Python recipe: month-on-month price change per CPI division, web scraping against the official index.

Inputs
  cpi_all_prices   the portal's Download -> CPI file (sheet "All CPI prices"): one row per day, shop and product,
                   columns Day, Web code, Store, Product id, Price (AED), Unit price (AED), ... (both months in it,
                   e.g. 1 Oct - 30 Nov; the portal gives up to 62 days per file, stack two files if needed)
  official_index   one row per division: division (01..13), name, and the official index of the two months in
                   columns named like the months, e.g. 2026-10 and 2026-11 (template: official_division_index_template.csv)
Output
  division_compare one row per division: scraped change %, official change %, difference (points), products, classes

Scraping side, the same steps as a CPI elementary index:
  1. price of a product in a month = mean of its daily prices (shelf price; the per-kg price when there is no shelf price),
     one product = one shop listing (Store + Product id);
  2. only products priced in BOTH months (matched sample, nothing carried or imputed);
  3. product relative = month2 / month1, relatives outside 1/3..3 dropped (a different product behind the same listing);
  4. class change = geometric mean of its products' relatives (Jevons); division change = geometric mean of its classes
     (equal weights: the official weights are not used here).
Official side: official change % = index month2 / index month1 - 1.

Locally: python dataiku/recipe_division_change.py <cpi_all_prices.xlsx|csv> <official_index.csv> [2026-10 2026-11]
"""
import sys

import numpy as np
import pandas as pd

MONTH1, MONTH2 = "2026-10", "2026-11"
FAR = 3.0
DIVISIONS = {"01": "الأغذية والمشروبات غير الكحولية", "02": "المشروبات الكحولية والتبغ", "03": "الملابس والأحذية",
             "04": "السكن والمياه والكهرباء والغاز", "05": "التجهيزات والمعدات المنزلية", "06": "الصحة", "07": "النقل",
             "08": "المعلومات والاتصالات", "09": "الترفيه والرياضة والثقافة", "10": "التعليم",
             "11": "المطاعم وخدمات الإقامة", "12": "التأمين والخدمات المالية", "13": "العناية الشخصية والحماية الاجتماعية"}


def scraped_change(prices, m1=MONTH1, m2=MONTH2):
    p = prices.rename(columns=lambda c: str(c).strip())
    code = p["Web code"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(12)
    price = pd.to_numeric(p["Price (AED)"], errors="coerce")
    if "Unit price (AED)" in p:
        price = price.fillna(pd.to_numeric(p["Unit price (AED)"], errors="coerce"))
    d = pd.DataFrame({"month": pd.to_datetime(p["Day"]).dt.strftime("%Y-%m"), "product": p["Store"].astype(str) + "|" + p["Product id"].astype(str),
                      "cls": code.str[:7], "division": code.str[:2], "price": price})
    d = d[(p["Web code"].notna()) & (code.str.fullmatch(r"\d{12}")) & (d["price"] > 0) & d["month"].isin([m1, m2])]
    m = d.groupby(["division", "cls", "product", "month"])["price"].mean().unstack("month")
    if m1 not in m or m2 not in m:
        raise SystemExit(f"the prices need both months {m1} and {m2}")
    m = m.dropna(subset=[m1, m2])
    m["rel"] = m[m2] / m[m1]
    m = m[m["rel"].between(1 / FAR, FAR)].reset_index()
    cls = m.groupby(["division", "cls"]).agg(rel=("rel", lambda r: np.exp(np.log(r).mean())), products=("rel", "size")).reset_index()
    div = cls.groupby("division").agg(rel=("rel", lambda r: np.exp(np.log(r).mean())), products=("products", "sum"),
                                      classes=("cls", "size")).reset_index()
    div["scraped_change_pct"] = (div["rel"] - 1) * 100
    return div.drop(columns="rel")


def official_change(off, m1=MONTH1, m2=MONTH2):
    o = off.rename(columns=lambda c: str(c).strip()).copy()
    o["division"] = o["division"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(2)
    o["official_change_pct"] = (pd.to_numeric(o[m2], errors="coerce") / pd.to_numeric(o[m1], errors="coerce") - 1) * 100
    return o[["division", "official_change_pct"]]


def compare(prices, off, m1=MONTH1, m2=MONTH2):
    out = scraped_change(prices, m1, m2).merge(official_change(off, m1, m2), on="division", how="outer")
    out["name"] = out["division"].map(DIVISIONS)
    out["difference_points"] = out["scraped_change_pct"] - out["official_change_pct"]
    cols = ["division", "name", "scraped_change_pct", "official_change_pct", "difference_points", "products", "classes"]
    return out[cols].sort_values("division").round({"scraped_change_pct": 2, "official_change_pct": 2, "difference_points": 2}).reset_index(drop=True)


if __name__ == "__main__" and len(sys.argv) > 2:
    src = sys.argv[1]
    prices = pd.read_excel(src, sheet_name="All CPI prices") if src.endswith(".xlsx") else pd.read_csv(src, dtype={"Web code": str})
    off = pd.read_csv(sys.argv[2], dtype={"division": str})
    months = sys.argv[3:5] if len(sys.argv) > 4 else [MONTH1, MONTH2]
    print(compare(prices, off, *months).to_string(index=False))
elif __name__ == "__main__":
    import dataiku
    prices = dataiku.Dataset("cpi_all_prices").get_dataframe()
    off = dataiku.Dataset("official_index").get_dataframe()
    dataiku.Dataset("division_compare").write_with_schema(compare(prices, off))
