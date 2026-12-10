"""Everything Emirates for one week, on the office PC with the installed Google Chrome: Emirates flights (tickets survey)
and Emirates Holidays packages (packages survey, the "الإماراتية" column).

usage: python pc_emirates.py TICKET_OUT TICKET_BACK CHECKIN CHECKOUT
  e.g. python pc_emirates.py 2026-12-18 2026-12-25 2026-12-18 2026-12-22

1. Emirates flights, automatic (ek_fares.py, emirates.com in Chrome): 10 routes, one-way per leg, lowest / highest
   economy fare per day. If emirates.com shows a human check, do it yourself in the window; the script waits.
2. Emirates Holidays, assisted: for every hotel of templates/pkg_targets_*.json Chrome opens emiratesholidays.com and the
   console shows what to search (city, hotel, dates, 1 adult, Emirates flight, Bed & Breakfast if offered, cheapest room).
   When the holiday total is on screen press Enter: the script reads the AED total from the page, you accept it (Enter)
   or type the right number, and it saves a screenshot. Type s to skip a hotel (not offered), q to stop (resume later).
   Bangkok and Kuala Lumpur: one more day (the Emirates flight lands the next day), as in the dnata survey.
3. Writes out/emirates_<CHECKIN>_<TICKET_BACK>.xlsx (sheet «طيران الإماراتية» and sheet «الإماراتية للعطلات» + screenshots).
   Send that file (and the runs_emirates_* folder) back; the prices go into the month files.
Running again resumes: legs and hotels already done are not asked again.
"""
import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import browser  # noqa: E402

EKH_HOME = "https://www.emiratesholidays.com/ae_en"
PRICE = re.compile(r"AED\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)


def flights(out_d, back_d, R):
    try:
        import scrapling  # noqa: F401
    except ImportError:
        print("Emirates flights skipped: Scrapling is not installed (pip install \"scrapling[fetchers]\")", flush=True)
        return
    subprocess.run([sys.executable, "ek_fares.py", out_d, back_d, os.path.join(R, "ek_res.json")], cwd=HERE)


async def holidays(ci, co, R):
    from playwright.async_api import async_playwright
    res_path = os.path.join(HERE, R, "ekh_res.json")
    res = json.load(open(res_path, encoding="utf-8")) if os.path.exists(res_path) else {}
    shots = os.path.join(HERE, R, "ekh_shots")
    os.makedirs(shots, exist_ok=True)
    late_co = (dt.date.fromisoformat(co) + dt.timedelta(days=1)).isoformat()
    targets = [(t, co) for t in json.load(open(os.path.join(HERE, "templates", "pkg_targets_main.json"), encoding="utf-8"))]
    targets += [(t, late_co) for t in json.load(open(os.path.join(HERE, "templates", "pkg_targets_late.json"), encoding="utf-8"))]
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(browser.profile("ekh"), headless=False, no_viewport=True,
                                                         locale="en-US", **browser.launch_kwargs())
        pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await pg.goto(EKH_HOME, wait_until="domcontentloaded", timeout=90000)
        for t, t_co in sorted(targets, key=lambda x: x[0]["row"]):
            key = str(t["row"])
            if key in res:
                continue
            print("\n" + "=" * 70)
            print(f"Row {t['row']}: {t['city']}  |  hotel: {t['term']}  (office sheet: {t['sheet_name']})")
            print(f"Search in the Chrome window: Flight + Hotel, from Dubai, {ci} to {t_co}, 1 adult, Emirates flight,")
            print("Bed & Breakfast if offered (else the cheapest board), the cheapest room of that board.")
            ans = await asyncio.to_thread(input, "When the holiday TOTAL is on screen press Enter (s = not offered, q = stop): ")
            ans = ans.strip().lower()
            if ans == "q":
                break
            if ans == "s":
                res[key] = {"row": t["row"], "city": t["city"], "note": "not offered on Emirates Holidays for these dates"}
            else:
                text = await pg.inner_text("body")
                found = [float(x.replace(",", "")) for x in PRICE.findall(text)]
                guess = max(found) if found else None
                typed = await asyncio.to_thread(input, f"  Total read from the page: {guess if guess else 'none'} AED. Enter = accept, or type the right total: ")
                price = float(typed.replace(",", "")) if typed.strip() else guess
                shot = os.path.join(shots, f"{int(t['row']):02d}_{re.sub(r'[^A-Za-z0-9]+', '_', t['term'])[:40]}.png")
                await pg.screenshot(path=shot, full_page=False)
                res[key] = {"row": t["row"], "city": t["city"], "hotel": t["term"], "checkin": ci, "checkout": t_co,
                            "total": price, "url": pg.url, "screenshot": shot, "typed": bool(typed.strip())}
            json.dump(res, open(res_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("  saved.", res[key].get("total") or res[key].get("note"))
        await ctx.close()
    return res


def workbook(out_path, R, ci, back_d):
    import openpyxl
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "طيران الإماراتية"; ws.sheet_view.rightToLeft = True
    ws.append(["الوجهة", "الاتجاه", "التاريخ", "أقل سعر", "أعلى سعر", "ملاحظة"])
    ek = os.path.join(HERE, R, "ek_res.json")
    for ap, r in (json.load(open(ek, encoding="utf-8")) if os.path.exists(ek) else {}).items():
        for leg in ("out", "back"):
            x = r.get(leg)
            ws.append([ap, "الذهاب" if leg == "out" else "العودة", (x or {}).get("date"), (x or {}).get("lowest"),
                       (x or {}).get("highest"), "" if x else r.get(leg + "_error", "لم يُسحب")])
    h = wb.create_sheet("الإماراتية للعطلات"); h.sheet_view.rightToLeft = True
    h.append(["الصف", "المدينة", "الفندق", "الدخول", "الخروج", "الإجمالي (درهم)", "ملاحظة", "لقطة الشاشة"])
    ekh = os.path.join(HERE, R, "ekh_res.json")
    data = json.load(open(ekh, encoding="utf-8")) if os.path.exists(ekh) else {}
    for k in sorted(data, key=int):
        v = data[k]
        h.append([v["row"], v["city"], v.get("hotel"), v.get("checkin"), v.get("checkout"), v.get("total"),
                  v.get("note") or ("السعر مكتوب باليد" if v.get("typed") else ""), os.path.basename(v.get("screenshot") or "")])
    s = wb.create_sheet("لقطات الإماراتية")
    row = 1
    for k in sorted(data, key=int):
        v = data[k]
        if v.get("screenshot") and os.path.exists(v["screenshot"]):
            s.cell(row, 1).value = f"{v['row']} - {v.get('hotel')} - AED {v.get('total')}"; s.cell(row, 1).font = Font(bold=True)
            img = XLImage(v["screenshot"]); img.width, img.height = img.width // 2, img.height // 2
            s.add_image(img, f"A{row + 1}"); row += 28
    for w in (ws, h):
        for c in w[1]:
            c.font = Font(bold=True)
    wb.save(out_path)
    print("\nDone:", out_path)


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    out_d, back_d, ci, co = sys.argv[1:5]
    R = f"runs_emirates_{ci}_{back_d}"
    os.makedirs(os.path.join(HERE, R), exist_ok=True)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    flights(out_d, back_d, R)
    asyncio.run(holidays(ci, co, R))
    workbook(os.path.join(HERE, "out", f"emirates_{ci}_{back_d}.xlsx"), R, ci, back_d)


if __name__ == "__main__":
    main()
