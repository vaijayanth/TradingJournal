"""Pull NSE's official trading holiday list (equity + F&O) into market-data/nse_holidays.json.

Run once a year when NSE publishes the next calendar (usually December), or when a holiday is added.
Needs www.nseindia.com and www.nseindia.in (NSE redirects to .in) in the network allow-list.
Keeps earlier years already in the file (including holidays observed from bhavcopy gaps) and merges the new list.
Usage: python scripts/fetch_nse_holidays.py [--dry]
"""
import json, subprocess, sys, tempfile, os
from datetime import datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "market-data" / "nse_holidays.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch():
    jar = tempfile.mktemp()
    subprocess.run(["curl", "-s", "-L", "-m", "25", "-A", UA, "-c", jar, "-o", os.devnull,
                    "https://www.nseindia.com/resources/exchange-communication-holidays"], check=True)
    r = subprocess.run(["curl", "-s", "-L", "-m", "25", "-A", UA, "-b", jar, "-c", jar,
                        "-H", "Accept: application/json, text/plain, */*",
                        "-H", "Referer: https://www.nseindia.in/resources/exchange-communication-holidays",
                        "https://www.nseindia.com/api/holiday-master?type=trading"], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def main():
    d = fetch()
    new = {}
    for seg in ("CM", "FO"):
        for x in d.get(seg, []):
            iso = datetime.strptime(x["tradingDate"], "%d-%b-%Y").date().isoformat()
            new.setdefault(iso, x["description"].strip())
    old = json.loads(OUT.read_text()) if OUT.exists() else {"holidays": []}
    hol = sorted(set(old.get("holidays", [])) | set(new))
    years = sorted({h[:4] for h in new})
    out = {"source": f"NSE holiday-master (trading holidays, equity + F&O), pulled {datetime.now().date()}; earlier dates observed from bhavcopy gaps; 2026-12-25 confirmed by NSE",
           "calendar_years_from_nse": years,
           "pending": "Add the next calendar when NSE publishes it (run this script in December). Weekend dates in the list are harmless. Special sessions (Muhurat) are in special_sessions.json.",
           "names": {k: new[k] for k in sorted(new)},
           "holidays": hol}
    if "--dry" in sys.argv:
        print(json.dumps(out, indent=1)[:2000]); return
    OUT.write_text(json.dumps(out, indent=1))
    print(f"wrote {OUT}: {len(hol)} dates, NSE years {years}")


if __name__ == "__main__":
    main()
