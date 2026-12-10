"""Dataiku Python recipe: one CPI item list from web scraping, with the field survey filling what scraping lacks.

Inputs
  cpi_all_prices  the portal's Download -> CPI file (sheet "All CPI prices"): one row per day, shop and product, with
                  columns Day, Store, Product id, Price (AED), Unit price (AED), Basket item codes (the basket items a
                  product was matched to, "011110101 | 011110102"). Both months in it.
                  Or instead: per-store monthly prices with columns item_code, store, month (2026-10), price_official_unit
                  (the price already in the field report's unit). Then each store counts as one product.
  field_report    the field survey as Dataiku reads it: item code, description, unit, then one price column per month.
                  Arabic headers work as pasted (رمز السلعة, وصف السلعة, وحدة بيع السلعة, أغسطس, سبتمبر, أكتوبر, نوفمبر);
                  month columns may also be named 2026-10, 2026-11.
Outputs
  item_prices     one row per field item: the web price and the field price of both months, the source used, the
                  item relative, and how far the web price is from the field price
  division_cpi    one row per division: change % from the combined item list, from web items only, from field only

Per item, one source for both months (never web in one month and field in the other):
  web    when at least one scraped product matched to the item has a price in both months. Product price in a month =
         mean of its daily prices; item relative = geometric mean of its products' relatives; item price = mean of
         its products' month prices.
  field  otherwise, when the field report has a price above 0 in both months.
  none   neither.
Relatives outside 1/3..3 are left out of the index and flagged (e.g. a placeholder price of 1).
Class change = geometric mean of its items' relatives (Jevons), class = first 7 digits of the item code; division
change = geometric mean of its classes. Equal weights: the basket weights are not used.

Locally: python dataiku/recipe_field_fill.py <cpi_all_prices.xlsx|csv|store_month.tsv> <field_report.csv|tsv|xlsx> <out.xlsx> [2026-10 2026-11]
"""
import re
import sys

import numpy as np
import pandas as pd

MONTH1, MONTH2 = "2026-10", "2026-11"
FAR = 3.0
AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7,
             "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
DIVISIONS = {"01": "الأغذية والمشروبات غير الكحولية", "02": "المشروبات الكحولية والتبغ", "03": "الملابس والأحذية",
             "04": "السكن والمياه والكهرباء والغاز", "05": "التجهيزات والمعدات المنزلية", "06": "الصحة", "07": "النقل",
             "08": "المعلومات والاتصالات", "09": "الترفيه والرياضة والثقافة", "10": "التعليم",
             "11": "المطاعم وخدمات الإقامة", "12": "التأمين والخدمات المالية", "13": "العناية الشخصية والحماية الاجتماعية"}


def gmean(x):
    return float(np.exp(np.log(np.asarray(x, dtype=float)).mean()))


def read_field(field, m1=MONTH1, m2=MONTH2):
    """Field report -> item_code, name, unit, field price of m1 and m2."""
    f = field.copy()
    cols = [str(c).strip() for c in f.columns]
    year = m1[:4]
    names = {}
    for i, c in enumerate(cols):
        if re.fullmatch(r"\d{4}-\d{2}", c):
            names[c] = c
        elif c in AR_MONTHS:
            mon = f"{year}-{AR_MONTHS[c]:02d}"
            names[c] = mon if mon <= m2 else f"{int(year) - 1}-{AR_MONTHS[c]:02d}"
    f.columns = cols
    f = f.rename(columns=names)
    f = f.rename(columns={cols[0]: "item_code", cols[1]: "name", cols[2]: "unit"})
    for m in (m1, m2):
        if m not in f:
            raise SystemExit(f"the field report has no column for {m} (columns: {cols})")
    f["item_code"] = f["item_code"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(9)
    f = f[f["item_code"].str.fullmatch(r"\d{9}")]
    out = pd.DataFrame({"item_code": f["item_code"], "name": f["name"].astype(str).str.strip(), "unit": f["unit"].astype(str).str.strip()})
    for m in (m1, m2):
        out[f"field_{m}"] = pd.to_numeric(f[m], errors="coerce")
    return out.drop_duplicates("item_code").reset_index(drop=True)


def web_items(prices, m1=MONTH1, m2=MONTH2):
    """Portal CPI rows -> per basket item: web price of m1 and m2, item relative, products used."""
    p = prices.rename(columns=lambda c: str(c).strip())
    price = pd.to_numeric(p["Price (AED)"], errors="coerce")
    if "Unit price (AED)" in p:
        price = price.fillna(pd.to_numeric(p["Unit price (AED)"], errors="coerce"))
    d = pd.DataFrame({"month": pd.to_datetime(p["Day"]).dt.strftime("%Y-%m"),
                      "product": p["Store"].astype(str) + "|" + p["Product id"].astype(str),
                      "codes": p["Basket item codes"].fillna("").astype(str), "price": price})
    d = d[(d["price"] > 0) & d["month"].isin([m1, m2]) & (d["codes"].str.strip() != "")]
    d["item_code"] = d["codes"].str.split("|")
    d = d.explode("item_code")
    d["item_code"] = d["item_code"].str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(9)
    d = d[d["item_code"].str.fullmatch(r"\d{9}")]
    cols = ["item_code", f"web_{m1}", f"web_{m2}", "web_rel", "web_products"]
    if d.empty:
        return pd.DataFrame(columns=cols)
    m = d.groupby(["item_code", "product", "month"])["price"].mean().unstack("month")
    if m1 not in m or m2 not in m:
        return pd.DataFrame(columns=cols)
    m = m.dropna(subset=[m1, m2]).reset_index()
    m["rel"] = m[m2] / m[m1]
    g = m.groupby("item_code").agg(**{f"web_{m1}": (m1, "mean"), f"web_{m2}": (m2, "mean"),
                                      "web_rel": ("rel", gmean), "web_products": ("rel", "size")})
    return g.reset_index()


def web_items_store_month(prices, m1=MONTH1, m2=MONTH2):
    """Per-store monthly prices (item_code, store, month, price_official_unit) -> the same per-item table as web_items.

    Each store is one observation: its relative is its m2 price over its m1 price, so only stores priced in both
    months count (a store that joined in m2 changes nothing). Store relatives outside 1/3..3 are dropped first."""
    p = prices.rename(columns=lambda c: str(c).strip())
    d = pd.DataFrame({"item_code": p["item_code"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(9),
                      "store": p["store"].astype(str).str.strip(), "month": p["month"].astype(str).str[:7],
                      "price": pd.to_numeric(p["price_official_unit"], errors="coerce")})
    d = d[(d["price"] > 0) & d["month"].isin([m1, m2])]
    cols = ["item_code", f"web_{m1}", f"web_{m2}", "web_rel", "web_products"]
    m = d.groupby(["item_code", "store", "month"])["price"].mean().unstack("month")
    if m1 not in m or m2 not in m:
        return pd.DataFrame(columns=cols)
    m = m.dropna(subset=[m1, m2]).reset_index()
    m["rel"] = m[m2] / m[m1]
    m = m[m["rel"].between(1 / FAR, FAR)]
    g = m.groupby("item_code").agg(**{f"web_{m1}": (m1, "mean"), f"web_{m2}": (m2, "mean"),
                                      "web_rel": ("rel", gmean), "web_products": ("rel", "size")})
    return g.reset_index()


def combine(field, web, m1=MONTH1, m2=MONTH2):
    it = field.merge(web, on="item_code", how="left")
    it["web_products"] = it["web_products"].fillna(0).astype(int)
    has_web = it["web_products"] > 0
    has_field = (it[f"field_{m1}"] > 0) & (it[f"field_{m2}"] > 0)
    it["source"] = np.where(has_web, "web", np.where(has_field, "field", "none"))
    it[f"price_{m1}"] = np.where(has_web, it[f"web_{m1}"], np.where(has_field, it[f"field_{m1}"], np.nan))
    it[f"price_{m2}"] = np.where(has_web, it[f"web_{m2}"], np.where(has_field, it[f"field_{m2}"], np.nan))
    field_rel = it[f"field_{m2}"] / it[f"field_{m1}"]
    it["field_rel"] = field_rel.where(has_field)
    it["relative"] = np.where(has_web, it["web_rel"], it["field_rel"])
    it["web_vs_field_pct"] = ((it[f"web_{m2}"] / it[f"field_{m2}"] - 1) * 100).where(has_web & (it[f"field_{m2}"] > 0))
    it["in_index"] = it["relative"].between(1 / FAR, FAR)
    note = pd.Series("", index=it.index)
    note[(it["source"] != "none") & ~it["in_index"]] = "relative outside 1/3..3: left out"
    note[it["source"] == "none"] = "no price in both months"
    low = (it[f"field_{m1}"] <= 1) | (it[f"field_{m2}"] <= 1)
    note[low] = (note[low] + "; field price <= 1 (placeholder?)").str.strip("; ")
    it["note"] = note
    it["division"] = it["item_code"].str[:2]
    it["cpi_class"] = it["item_code"].str[:7]
    return it


def division_changes(it, rel_col="relative"):
    x = it[it[rel_col].between(1 / FAR, FAR)]
    if x.empty:
        return pd.DataFrame(columns=["division", "change_pct", "items", "classes"])
    cls = x.groupby(["division", "cpi_class"]).agg(rel=(rel_col, gmean), items=(rel_col, "size")).reset_index()
    div = cls.groupby("division").agg(rel=("rel", gmean), items=("items", "sum"), classes=("cpi_class", "size")).reset_index()
    div["change_pct"] = (div["rel"] - 1) * 100
    return div.drop(columns="rel")


def division_table(it):
    comb = division_changes(it).rename(columns={"change_pct": "combined_change_pct", "items": "items_in_index", "classes": "classes"})
    webo = division_changes(it[it["source"] == "web"], "web_rel")[["division", "change_pct"]].rename(columns={"change_pct": "web_only_change_pct"})
    fld = division_changes(it, "field_rel")[["division", "change_pct"]].rename(columns={"change_pct": "field_only_change_pct"})
    cnt = it.groupby("division").agg(items=("item_code", "size"), from_web=("source", lambda s: int((s == "web").sum())),
                                     from_field=("source", lambda s: int((s == "field").sum())),
                                     no_price=("source", lambda s: int((s == "none").sum()))).reset_index()
    out = cnt.merge(comb, on="division", how="left").merge(webo, on="division", how="left").merge(fld, on="division", how="left")
    out.insert(1, "name", out["division"].map(DIVISIONS))
    out["web_share_pct"] = out["from_web"] / out["items"] * 100
    for c in ("combined_change_pct", "web_only_change_pct", "field_only_change_pct", "web_share_pct"):
        out[c] = out[c].round(2)
    return out[["division", "name", "items", "from_web", "from_field", "no_price", "web_share_pct", "items_in_index", "classes",
                "combined_change_pct", "field_only_change_pct", "web_only_change_pct"]]


def item_table(it, m1=MONTH1, m2=MONTH2):
    cols = ["item_code", "name", "unit", "division", "cpi_class", "source", f"price_{m1}", f"price_{m2}", "relative", "in_index",
            f"web_{m1}", f"web_{m2}", "web_products", f"field_{m1}", f"field_{m2}", "web_vs_field_pct", "note"]
    t = it[cols].copy()
    for c in (f"price_{m1}", f"price_{m2}", f"web_{m1}", f"web_{m2}", f"field_{m1}", f"field_{m2}"):
        t[c] = t[c].round(4)
    t["relative"] = t["relative"].round(6)
    t["web_vs_field_pct"] = t["web_vs_field_pct"].round(2)
    return t


def run(prices, field, m1=MONTH1, m2=MONTH2):
    cols = {str(c).strip() for c in prices.columns}
    web = web_items_store_month(prices, m1, m2) if "price_official_unit" in cols else web_items(prices, m1, m2)
    it = combine(read_field(field, m1, m2), web, m1, m2)
    return item_table(it, m1, m2), division_table(it)


def _read(path, **kw):
    if path.endswith(".xlsx"):
        return pd.read_excel(path, **kw)
    return pd.read_csv(path, sep="\t" if path.endswith(".tsv") else ",", dtype=str, encoding="utf-8-sig")


if __name__ == "__main__" and len(sys.argv) >= 4:
    m1, m2 = (sys.argv[4], sys.argv[5]) if len(sys.argv) >= 6 else (MONTH1, MONTH2)
    src = sys.argv[1]
    if src.endswith(".xlsx"):
        sheets = pd.read_excel(src, sheet_name=None, dtype={"Basket item codes": str, "item_code": str})
        prices = sheets.get("All CPI prices", next(iter(sheets.values())))
    else:
        prices = pd.read_csv(src, sep="\t" if src.endswith(".tsv") else ",", dtype={"Basket item codes": str, "item_code": str},
                             encoding="utf-8-sig")
    items, divs = run(prices, _read(sys.argv[2], dtype={0: str}), m1, m2)
    with pd.ExcelWriter(sys.argv[3]) as w:
        divs.to_excel(w, sheet_name="division_cpi", index=False)
        items.to_excel(w, sheet_name="item_prices", index=False)
    print(divs.to_string(index=False))
elif __name__ == "__main__":
    import dataiku
    prices = dataiku.Dataset("cpi_all_prices").get_dataframe()
    field = dataiku.Dataset("field_report").get_dataframe()
    items, divs = run(prices, field)
    dataiku.Dataset("item_prices").write_with_schema(items)
    dataiku.Dataset("division_cpi").write_with_schema(divs)
