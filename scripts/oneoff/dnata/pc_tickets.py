"""Air tickets for one week, on the office PC with the installed Google Chrome, end to end.

usage: python pc_tickets.py OUT_DATE BACK_DATE WEEK [MONTH_LABEL]
  e.g. python pc_tickets.py 2026-12-18 2026-12-25 3 "ديسمبر 2026"

Each airline from its own site, one after another, in a visible Chrome window:
  flydubai (flydubai.com: Delhi, Riyadh, Karachi, Colombo, Istanbul, Alexandria, Amman),
  Emirates (emirates.com, 10 routes; if a human check appears, do it yourself in the window: the script waits),
  Saudia (Riyadh), EgyptAir (Cairo), Royal Jordanian (Amman), British Airways (London).
Air India, Turkish and PIA stay manual. Then:
  out/tickets_<OUT>_<BACK>.xlsx          the week (office layout, flights and method sheets)
  out/تذاكر_الطيران_<MONTH_LABEL>.xlsx  the month (the two price sheets only; the week is added to it).
Results stay in runs_<OUT>_<BACK>/; running again only asks what is still missing.
"""
import datetime as dt
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEEKS = ("الأول", "الثاني", "الثالث", "الرابع", "الخامس")
AR_MONTH = {1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل", 5: "مايو", 6: "يونيو", 7: "يوليو", 8: "أغسطس", 9: "سبتمبر",
            10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر"}


def run(args, **env):
    print(">>", " ".join(args), flush=True)
    r = subprocess.run([sys.executable] + args, cwd=HERE, env={**os.environ, **env})
    if r.returncode:
        print(f"   (finished with code {r.returncode}; continuing with the next airline)", flush=True)


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    out_d, back_d, week = sys.argv[1], sys.argv[2], int(sys.argv[3])
    o, b = dt.date.fromisoformat(out_d), dt.date.fromisoformat(back_d)
    month = sys.argv[4] if len(sys.argv) > 4 else f"{AR_MONTH[o.month]} {o.year}"
    R = f"runs_{out_d}_{back_d}"
    os.makedirs(os.path.join(HERE, R), exist_ok=True)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    j = lambda n: os.path.join(R, n)
    compact = lambda d: d.replace("-", "")

    run(["fz_full.py", compact(out_d), compact(back_d), j("fz_res.json"), "DEL", "RUH", "KHI", "CMB", "IST", "ALY", "AMM"])
    try:
        import scrapling  # noqa: F401  (Emirates runs through Scrapling with the installed Chrome)
        run(["ek_fares.py", out_d, back_d, j("ek_res.json")])
    except ImportError:
        print("Emirates skipped: Scrapling is not installed (pip install \"scrapling[fetchers]\")", flush=True)
    run(["air_saudia.py", out_d, back_d, j("air_saudia_res.json"), "RUH"])
    run(["air_egyptair.py", compact(out_d), compact(back_d), j("air_egyptair_res.json")])
    run(["air_rj.py", out_d, back_d, j("air_rj_res.json"), "AMM"])
    run(["air_ba.py", out_d, back_d, j("air_ba_res.json")])

    week_xlsx = os.path.join("out", f"tickets_{out_d}_{back_d}.xlsx")
    run(["write_tickets_week.py", "templates/office_tickets.xlsx", R, week_xlsx, out_d, back_d])
    title = f"الأسبوع {WEEKS[week - 1]}: ذهاب {o.day}، عودة {b.day} {AR_MONTH[b.month]}"
    month_xlsx = os.path.join("out", f"تذاكر_الطيران_{month.replace(' ', '_')}.xlsx")
    run(["build_december.py", str(week), "templates/office_packages.xlsx", "templates/office_tickets.xlsx", "-", week_xlsx,
         "-", month_xlsx, "-", title], MONTH_LABEL=month)
    print("\nDone.\n  week file :", os.path.join(HERE, week_xlsx), "\n  month file:", os.path.join(HERE, month_xlsx))


if __name__ == "__main__":
    main()
