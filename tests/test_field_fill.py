import math
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "dataiku"))
import recipe_field_fill as rf  # noqa: E402


def test_field_fill_hand_calculated():
    field = pd.DataFrame({
        "رمز السلعة": ["011110101", "011110102", "011120101", "031100101", "132110101", "011210301"],
        "وصف السلعة": ["a", "b", "c", "d", "gold", "sheep"],
        "وحدة بيع السلعة": ["1", "1", "1", "1", "1", "1"],
        "أكتوبر": ["10", "20", "5", "100", "1", ""],
        "نوفمبر": ["11", "20", "5", "110", "400", "50"],
    })
    prices = pd.DataFrame({
        "Day": ["2026-10-12", "2026-10-20", "2026-11-05", "2026-10-12", "2026-11-05", "2026-11-06"],
        "Store": ["L", "L", "L", "C", "C", "C"],
        "Product id": ["1", "1", "1", "2", "2", "9"],
        "Price (AED)": [8, 10, 9.9, 4, 5, 7],
        "Unit price (AED)": [None] * 6,
        "Basket item codes": ["011110101", "011110101", "011110101", "011110101 | 011120101", "011110101 | 011120101", "011110102"],
    })
    items, divs = rf.run(prices, field)
    it = items.set_index("item_code")
    # 011110101: web, products L (9 -> 9.9) and C (4 -> 5): sqrt(1.1 * 1.25)
    assert it.loc["011110101", "source"] == "web"
    assert math.isclose(it.loc["011110101", "relative"], math.sqrt(1.1 * 1.25), rel_tol=1e-6)
    # 011110102: its web product has November only -> field (20 -> 20)
    assert it.loc["011110102", "source"] == "field" and it.loc["011110102", "relative"] == 1
    assert it.loc["011120101", "source"] == "web" and math.isclose(it.loc["011120101", "relative"], 1.25)
    assert it.loc["132110101", "in_index"] == False  # noqa: E712  placeholder 1 -> 400: left out
    assert it.loc["011210301", "source"] == "none"
    d = divs.set_index("division")
    c1 = math.sqrt(math.sqrt(1.1 * 1.25) * 1.0)          # class 0111101 (two items)
    exp01 = (math.sqrt(c1 * 1.25) - 1) * 100            # classes 0111101 and 0111201
    assert math.isclose(d.loc["01", "combined_change_pct"], round(exp01, 2), abs_tol=0.006)
    assert math.isclose(d.loc["03", "combined_change_pct"], 10.0)
    assert d.loc["01", "from_web"] == 2 and d.loc["01", "from_field"] == 1 and d.loc["01", "no_price"] == 1
