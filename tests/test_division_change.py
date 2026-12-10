"""dataiku/recipe_division_change.py: month-on-month change per CPI division, scraped vs official."""
import math
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dataiku"))
import recipe_division_change as R  # noqa: E402


def rows(code, store, pid, oct_prices, nov_prices):
    out = [{"Day": f"2026-10-{15 + i}", "Web code": code, "Store": store, "Product id": pid, "Price (AED)": p} for i, p in enumerate(oct_prices)]
    out += [{"Day": f"2026-11-{10 + i}", "Web code": code, "Store": store, "Product id": pid, "Price (AED)": p} for i, p in enumerate(nov_prices)]
    return out


def test_division_change_matches_hand_calculation():
    data = []
    # division 01, class 0111101: two products, relatives 1.10 and 0.90 -> Jevons sqrt(0.99)
    data += rows("011110100001", "Lulu", "a", [10, 10], [11, 11])
    data += rows("011110100002", "Lulu", "b", [20], [18])
    # division 01, class 0112201: one product, monthly means 4 and 5 -> 1.25
    data += rows("011220100001", "Carrefour", "c", [3, 5], [5])
    # dropped: only in October; relative 5 (outside 1/3..3); no code
    data += rows("011220100002", "Carrefour", "d", [7], [])
    data += rows("011220100003", "Carrefour", "e", [2], [10])
    data += [{"Day": "2026-11-12", "Web code": None, "Store": "Zara", "Product id": "z", "Price (AED)": 99}]
    # division 03: one product, relative 0.8
    data += rows("031210700001", "Max", "f", [50], [40])
    off = pd.DataFrame({"division": ["01", "03", "05"], "2026-10": [100, 100, 100], "2026-11": [101.5, 98, 100]})
    out = R.compare(pd.DataFrame(data), off).set_index("division")

    want_01 = (math.sqrt(math.sqrt(1.1 * 0.9) * 1.25) - 1) * 100     # geometric mean of the two class relatives
    assert abs(out.loc["01", "scraped_change_pct"] - round(want_01, 2)) < 1e-9
    assert out.loc["01", "products"] == 3 and out.loc["01", "classes"] == 2
    assert out.loc["03", "scraped_change_pct"] == -20.0
    assert out.loc["01", "official_change_pct"] == 1.5 and out.loc["03", "official_change_pct"] == -2.0
    assert out.loc["03", "difference_points"] == -18.0
    assert pd.isna(out.loc["05", "scraped_change_pct"]) and out.loc["05", "official_change_pct"] == 0.0
    assert out.loc["01", "name"] == "الأغذية والمشروبات غير الكحولية"
