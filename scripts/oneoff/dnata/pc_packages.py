"""dnata holiday packages for one week, on the office PC with the installed Google Chrome, end to end.

usage: python pc_packages.py CHECKIN CHECKOUT WEEK [MONTH_LABEL]
  e.g. python pc_packages.py 2026-12-18 2026-12-22 3 "ديسمبر 2026"

1. prices every hotel of templates/pkg_targets_main.json (CHECKIN to CHECKOUT) and pkg_targets_late.json (Bangkok, Kuala
   Lumpur: one more day, the Emirates flight lands the next day), then a second pass for the hotels with no price;
2. opens every hotel page for the page's own total and a screenshot (Maldives through the extras page, resort transfer);
3. writes the week workbook  out/dnata_packages_<CHECKIN>_<CHECKOUT>.xlsx  (office layout, details, screenshots);
4. adds the week to the month file  out/باقات_دناتا_<MONTH_LABEL>.xlsx  (prices + screenshots only; created on the
   first week, the next weeks are added to it).
Results stay in runs_<CHECKIN>_<CHECKOUT>/; running again resumes (hotels already priced are not asked again).
One dnata window at a time.
"""
import datetime as dt
import json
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
        print(f"   (finished with code {r.returncode}; continuing)", flush=True)


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    ci, co, week = sys.argv[1], sys.argv[2], int(sys.argv[3])
    d_ci, d_co = dt.date.fromisoformat(ci), dt.date.fromisoformat(co)
    month = sys.argv[4] if len(sys.argv) > 4 else f"{AR_MONTH[d_ci.month]} {d_ci.year}"
    co_late = (d_co + dt.timedelta(days=1)).isoformat()
    R = f"runs_{ci}_{co}"
    os.makedirs(os.path.join(HERE, R), exist_ok=True)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    j = lambda n: os.path.join(R, n)

    for tg, out, c_out in (("templates/pkg_targets_main.json", j("pkg_main.json"), co),
                           ("templates/pkg_targets_late.json", j("pkg_late.json"), co_late)):
        for _ in range(2):                         # second pass: only the hotels still without a price
            resume = ["resume"] if os.path.exists(os.path.join(HERE, out)) else []
            run(["dnata_packages.py", tg, out] + resume, CHECKIN=ci, CHECKOUT=c_out)

    m = json.load(open(os.path.join(HERE, j("pkg_main.json")), encoding="utf-8"))
    json.dump({k: v for k, v in m.items() if v.get("city") != "Maldives"}, open(os.path.join(HERE, j("pkg_main_nomal.json")), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({k: v for k, v in m.items() if v.get("city") == "Maldives" and v.get("total")}, open(os.path.join(HERE, j("pkg_maldives.json")), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    shots = j("shots")
    run(["shots.py", j("pkg_main_nomal.json"), j("shots_main.json")], CHECKIN=ci, CHECKOUT=co, NIGHTS=str((d_co - d_ci).days), SHOTDIR=shots)
    run(["shots.py", j("pkg_late.json"), j("shots_late.json")], CHECKIN=ci, CHECKOUT=co_late, NIGHTS=str((d_co - d_ci).days), SHOTDIR=shots)
    run(["shots_next.py", j("pkg_maldives.json"), j("shots_maldives.json")], CHECKIN=ci, CHECKOUT=co, NIGHTS=str((d_co - d_ci).days), SHOTDIR=shots)
    for n in ("shots_main.json", "shots_late.json", "shots_maldives.json"):
        if not os.path.exists(os.path.join(HERE, j(n))):
            json.dump({}, open(os.path.join(HERE, j(n)), "w"))

    week_xlsx = os.path.join("out", f"dnata_packages_{ci}_{co}.xlsx")
    run(["write_pkg_week.py", "templates/office_packages.xlsx", week_xlsx, ci, co,
         f"{j('pkg_main.json')}:{j('shots_main.json')}", f"{j('pkg_maldives.json')}:{j('shots_maldives.json')}",
         f"{j('pkg_late.json')}:{j('shots_late.json')}", "--next", j("shots_maldives.json")])
    title = f"الأسبوع {WEEKS[week - 1]}: {d_ci.day}-{d_co.day} {AR_MONTH[d_ci.month]} ({(d_co - d_ci).days} ليالي)"
    month_xlsx = os.path.join("out", f"باقات_دناتا_{month.replace(' ', '_')}.xlsx")
    run(["build_december.py", str(week), "templates/office_packages.xlsx", "templates/office_tickets.xlsx", week_xlsx, "-",
         month_xlsx, "-", title, "-"], MONTH_LABEL=month)
    print("\nDone.\n  week file :", os.path.join(HERE, week_xlsx), "\n  month file:", os.path.join(HERE, month_xlsx))


if __name__ == "__main__":
    main()
