"""Everything Emirates for one week, in the Google Chrome installed on this PC (Scrapling stealth mode, allowed for
emirates.com and emiratesholidays.com in CLAUDE.md). One file, nothing else needed.

Once:   pip install "scrapling[fetchers]" openpyxl pillow
        (no "scrapling install": the script uses the Google Chrome already on this PC)
Run:    python emirates_pc.py                       (tickets 18-25 Dec, holidays 18-22 Dec 2026)
        python emirates_pc.py 2027-01-08 2027-01-15 2027-01-08 2027-01-12     (ticket out/back, check-in/out)

1. Emirates flights (automatic): one-way economy search per leg on emirates.com; per day the lowest and highest
   fare over the flights shown. If the site shows a human check, do it yourself in the window; the script waits.
   If an automatic search fails, the script asks you to finish that search in the window, then reads the fares;
   a copy of the failed page goes to emirates_debug/ (send that folder back so the search can be fixed).
2. Emirates Holidays (you search, the script records): for each hotel the console says what to search.
   When the holiday total is on screen press Enter; accept the price it read (Enter) or type the right one.
   s = hotel not offered, q = stop (running again continues where you stopped).
Result: emirates_<checkin>_<ticket back>.xlsx next to this file (flights, holidays, screenshots). Send it back.
"""
import json
import os
import re
import sys
import time

from scrapling.fetchers import StealthySession

ROUTES = ["DEL", "LHR", "RUH", "KHI", "JFK", "CMB", "BKK", "IST", "CAI", "AMM"]
HOTELS = [  # (office sheet row, city, hotel, extra night: the Emirates flight lands the next day)
    (4, "Istanbul", "Radisson Blu Hotel, Istanbul Sisli", 0), (5, "Istanbul", "Dosso Dossi Hotels & SPA Golden Horn", 0),
    (6, "Istanbul", "Titanic City Taksim", 0), (7, "London", "DoubleTree by Hilton London - Tower of London", 0),
    (8, "London", "Park Plaza Riverbank London", 0), (9, "London", "Hilton London Metropole", 0),
    (10, "Munich", "Hilton Munich Park", 0), (11, "Munich", "Holiday Inn Munich City Centre", 0),
    (12, "Munich", "Pullman Munich", 0), (14, "Bangkok", "Holiday Inn Bangkok Silom", 1),
    (15, "Bangkok", "DoubleTree by Hilton Bangkok Ploenchit", 1), (16, "Bangkok", "Icon Bangkok", 1),
    (17, "Kuala Lumpur", "Traders Hotel Kuala Lumpur", 1), (18, "Kuala Lumpur", "Dorsett Kuala Lumpur", 1),
    (19, "Kuala Lumpur", "The Royale Chulan Kuala Lumpur", 1), (20, "Maldives", "Sun Siyam Olhuveli", 0),
    (21, "Maldives", "Meeru Maldives Resort Island", 0), (22, "Maldives", "Summer Island Maldives", 0),
    (24, "Amman", "Corp Amman Hotel", 0), (25, "Amman", "Grand Hyatt Amman", 0),
    (26, "Cairo", "Le Meridien Cairo Airport", 0), (27, "Cairo", "Novotel Cairo El Borg", 0),
    (28, "Cairo", "Holiday Inn Cairo City Stars", 0), (30, "Los Angeles", "Hilton Los Angeles Airport", 0),
    (31, "Los Angeles", "Luxe City Center", 0), (32, "Los Angeles", "InterContinental Los Angeles Downtown", 0),
    (34, "Makkah", "Movenpick Hotel & Residences Hajar Tower Makkah", 0), (35, "Makkah", "Fairmont Makkah Clock Royal Tower", 0),
]
PRICE = re.compile(r"AED\s*([\d,]+(?:\.\d+)?)")
# Emirates prices a ticket in the currency of the departure country: the return legs come in INR, GBP, SAR...
FARE = re.compile(r"\b(AED|INR|GBP|SAR|PKR|USD|LKR|THB|TRY|EGP|JOD|EUR)\s*([\d,]+(?:\.\d+)?)")
FLIGHT = re.compile(r"\bEK\s?(\d{1,4})\b")
CHECK = re.compile(r"(?i)press\s*(?:&|and)\s*hold|verify you are (?:a )?human|are you a robot|captcha|unusual traffic")
HERE = os.path.dirname(os.path.abspath(__file__))


def plus_day(day, n):
    return time.strftime("%Y-%m-%d", time.gmtime(time.mktime(time.strptime(day, "%Y-%m-%d")) + n * 86400 + 43200))


def click_box(page, selector, text=None):
    """Click the first visible match (emirates.com keeps hidden copies of every widget)."""
    boxes = page.evaluate("""([sel, text]) => [...document.querySelectorAll(sel)]
        .filter(e => !text || e.innerText.includes(text))
        .map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })
        .filter(b => b[2] > 0 && b[3] > 0)""", [selector, text])
    if not boxes:
        raise RuntimeError(f"nothing visible for {selector} {text or ''}")
    x, y, w, h = boxes[0]
    page.mouse.click(x + w / 2, y + h / 2)


def search_leg(page, frm, to, day):
    """One-way economy search on the loaded emirates.com home page; returns the results page text, or 'REFUSED'."""
    page.wait_for_timeout(3000)
    if "accessrestricted" in page.url:
        return "REFUSED"
    for name in ("Accept", "Accept all", "Accept All"):
        if page.get_by_role("button", name=name).count():
            page.get_by_role("button", name=name).first.click(timeout=3000)
            break
    for field, code in (("Departure airport", frm), ("Arrival airport", to)):
        click_box(page, f'input[name="{field}"]')
        page.keyboard.press("Control+A"); page.keyboard.press("Backspace")
        page.keyboard.type(code, delay=120); page.wait_for_timeout(1500)
        page.keyboard.press("Enter"); page.wait_for_timeout(1000)
    one_way = page.evaluate("""() => { const t = e => (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().toLowerCase();
        const e = [...document.querySelectorAll('label, button, span, a, input, [role=radio], [role=tab]')]
          .filter(e => ['one way', 'one-way', 'oneway'].includes(t(e)) && e.getBoundingClientRect().width > 0)[0];
        if (!e) return false; e.click(); return true; }""")
    if not one_way:
        raise RuntimeError("one-way option not found")
    page.wait_for_timeout(800)
    y, m, d = (int(x) for x in day.split("-"))
    click_box(page, f'button[data-string="{d}{m - 1}{y}"]'); page.wait_for_timeout(1200)   # day + zero-based month + year
    click_box(page, "button.js-widget-submit", "Search flights")
    end = time.time() + 180
    while time.time() < end:
        page.wait_for_timeout(3000)
        if "accessrestricted" in page.url:
            return "REFUSED"
        text = page.inner_text("body")
        if CHECK.search(text):
            print("   human check on screen: please do it in the Chrome window", flush=True)
        elif FLIGHT.search(text) and FARE.search(text):
            page.wait_for_timeout(4000)
            return page.inner_text("body")
    return ""


def fares(text):
    """Cheapest economy price on each flight card (text from one EK number to the next); lowest and highest of the day,
    in the currency the site shows (the departure country's): converted to AED afterwards with that day's rate."""
    hits, price, cur = list(FLIGHT.finditer(text)), {}, set()
    for i, h in enumerate(hits):
        part = text[h.start(): hits[i + 1].start() if i + 1 < len(hits) else len(text)]
        eco = part.lower().find("economy")
        found = FARE.findall(part[eco:] if eco >= 0 else part)
        if found and "EK" + h.group(1) not in price:
            price["EK" + h.group(1)] = float(found[0][1].replace(",", "")); cur.add(found[0][0])
    if not price:
        return None
    return {"currency": "/".join(sorted(cur)), "lowest": min(price.values()), "highest": max(price.values()), "flights": price}


def save_page(page, key):
    """A copy of the page when a search fails, so the search code can be fixed from it (send the folder back)."""
    d = os.path.join(HERE, "emirates_debug"); os.makedirs(d, exist_ok=True)
    page.screenshot(path=os.path.join(d, key + ".png"))
    open(os.path.join(d, key + ".html"), "w", encoding="utf-8").write(page.content())


def by_hand(page, frm, to, day):
    """Fallback: you finish the search in the window, the script reads the fares shown."""
    print(f"   Please search it yourself in the Chrome window: one way, economy, 1 adult, {frm} -> {to}, {day}")
    if input("   When the flights and prices are on screen press Enter (s = skip this leg): ").strip().lower() == "s":
        return ""
    return page.inner_text("body")


def collect_flights(session, out_d, back_d, res, save):
    for ap in ROUTES:
        for leg, frm, to, day in (("out", "DXB", ap, out_d), ("back", ap, "DXB", back_d)):
            key = f"{ap}_{leg}"
            if key in res and "lowest" in res[key]:
                continue
            got = {}

            def act(page):
                try:
                    text = search_leg(page, frm, to, day)
                    if text == "REFUSED":
                        got["refused"] = True
                        print("   emirates.com refused this search (access restricted)")
                except Exception as e:
                    print(f"   automatic search failed: {str(e)[:120]}")
                    save_page(page, key)
                    text = ""
                got["text"] = by_hand(page, frm, to, day) if text in ("", "REFUSED") else text
                return page

            try:
                session.fetch("https://www.emirates.com/ae/english/", page_action=act)
            except Exception as e:
                print(f"   page did not open: {str(e)[:120]}")
            r = fares(got.get("text", "")) or {"note": "emirates.com refused the search (access restricted)" if got.get("refused")
                                               else "no fares read (search failed or skipped)"}
            res[key] = {"day": day, **r}
            print(key, day, r.get("currency", ""), r.get("lowest"), r.get("highest"), r.get("note", ""), flush=True)
            save()


def collect_holidays(session, ci, co, res, shots, save):
    def act(page):
        for row, city, hotel, extra in HOTELS:
            key = str(row)
            if key in res:
                continue
            out = plus_day(co, extra)
            print(f"\nRow {row}: {city} | {hotel}\n  Search: flight + hotel from Dubai, {ci} to {out}, 1 adult, Emirates flight,"
                  "\n  Bed & Breakfast if offered (else the cheapest board), the cheapest room of that board.")
            ans = input("  Total on screen? Enter = read it, s = not offered, q = stop: ").strip().lower()
            if ans == "q":
                break
            if ans == "s":
                res[key] = {"city": city, "hotel": hotel, "note": "not offered on Emirates Holidays for these dates"}
            else:
                read = [float(x.replace(",", "")) for x in PRICE.findall(page.inner_text("body"))]
                guess = max(read) if read else None
                typed = input(f"  Read AED {guess}. Enter = keep it, or type the right total: ").strip().replace(",", "")
                shot = os.path.join(shots, f"{row:02d}.png")
                page.screenshot(path=shot)
                res[key] = {"city": city, "hotel": hotel, "checkin": ci, "checkout": out,
                            "total": float(typed) if typed else guess, "typed": bool(typed), "url": page.url, "screenshot": shot}
            save()
        return page

    session.fetch("https://www.emiratesholidays.com/ae_en", page_action=act)


def workbook(path, res):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image
    wb = Workbook()
    f = wb.active; f.title = "طيران الإماراتية"; f.sheet_view.rightToLeft = True
    f.append(["الوجهة", "الاتجاه", "التاريخ", "العملة", "أقل سعر", "أعلى سعر", "ملاحظة"])
    for ap in ROUTES:
        for leg, name in (("out", "الذهاب"), ("back", "العودة")):
            r = res["flights"].get(f"{ap}_{leg}", {})
            f.append([ap, name, r.get("day"), r.get("currency"), r.get("lowest"), r.get("highest"), r.get("note", "")])
    h = wb.create_sheet("الإماراتية للعطلات"); h.sheet_view.rightToLeft = True
    h.append(["الصف", "المدينة", "الفندق", "الدخول", "الخروج", "الإجمالي (درهم)", "ملاحظة"])
    s, line = wb.create_sheet("لقطات"), 1
    for row, *_ in sorted(HOTELS):
        r = res["holidays"].get(str(row))
        if not r:
            continue
        h.append([row, r["city"], r["hotel"], r.get("checkin"), r.get("checkout"), r.get("total"),
                  r.get("note") or ("السعر مكتوب باليد" if r.get("typed") else "")])
        if r.get("screenshot") and os.path.exists(r["screenshot"]):
            s.cell(line, 1).value = f"{row} - {r['hotel']} - AED {r.get('total')}"
            img = Image(r["screenshot"]); img.width, img.height = img.width // 2, img.height // 2
            s.add_image(img, f"A{line + 1}"); line += 28
    wb.save(path)


def main(out_d="2026-12-18", back_d="2026-12-25", ci="2026-12-18", co="2026-12-22"):
    state = os.path.join(HERE, f"emirates_{ci}_{back_d}.json")
    res = json.load(open(state, encoding="utf-8")) if os.path.exists(state) else {"flights": {}, "holidays": {}}
    shots = os.path.join(HERE, f"emirates_{ci}_shots")
    os.makedirs(shots, exist_ok=True)
    save = lambda: json.dump(res, open(state, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with StealthySession(headless=False, real_chrome=True, locale="en-US", timeout=120000,
                         user_data_dir=os.path.join(HERE, "emirates_chrome_profile")) as session:
        if "--holidays-only" not in sys.argv:
            collect_flights(session, out_d, back_d, res["flights"], save)
        if "--flights-only" not in sys.argv:
            collect_holidays(session, ci, co, res["holidays"], shots, save)
    out = os.path.join(HERE, f"emirates_{ci}_{back_d}.xlsx")
    workbook(out, res)
    print("\nDone:", out)


if __name__ == "__main__":
    main(*[a for a in sys.argv[1:] if not a.startswith("--")])
    input("Press Enter to close.")
