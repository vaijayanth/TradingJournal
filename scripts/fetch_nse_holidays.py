"""Pull NSE's official trading holiday list (equity + F&O) into market-data/nse_holidays.json.

Run once a year when NSE publishes the next calendar (usually December), or when a holiday is added.
Needs www.nseindia.com and www.nseindia.in (NSE redirects to .in) in the network allow-list.
Keeps earlier years already in the file (including holidays observed from bhavcopy gaps) and merges the new list.
Years NSE has not published yet are filled from Zerodha's market holiday page (https://zerodha.com/marketintel/holiday-calendar/,
needs zerodha.com allowed): only rows marked for NSE, labelled as 'zerodha' in the file until NSE's own list replaces them.
Usage: python scripts/fetch_nse_holidays.py [--dry]
"""
import html, json, re, subprocess, sys, tempfile, os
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


def zerodha_page():
    """NSE trading holidays (weekday rows with an 'nse' mark, plus the weekend section) from Zerodha's page: {iso: name}."""
    r = subprocess.run(["curl", "-s", "-L", "-m", "30", "-A", UA, "https://zerodha.com/marketintel/holiday-calendar/"], capture_output=True, text=True, check=True)
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", r.stdout, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    lo, hi = t.find("Exchanges"), t.find("Settlement holidays")
    wk0, wk1 = t.find("Holidays falling on Saturday"), t.find("What is a settlement holiday")
    out = {}
    for seg in (t[lo:hi], t[wk0:wk1]):
        parts = re.split(r"(\d{2} [A-Z][a-z]{2} \d{4})", seg)
        for i in range(1, len(parts) - 1, 2):
            blk = parts[i + 1].split("\n")
            name = next((b.strip() for b in blk if b.strip() and b.strip() not in ("Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Long weekend", "trading", "-->")), "")
            if re.search(r"\bnse\b", parts[i + 1]):
                out.setdefault(datetime.strptime(parts[i], "%d %b %Y").date().isoformat(), name)
    return out


def main():
    d = fetch()
    new = {}
    for seg in ("CM", "FO"):
        for x in d.get(seg, []):
            iso = datetime.strptime(x["tradingDate"], "%d-%b-%Y").date().isoformat()
            new.setdefault(iso, x["description"].strip())
    old = json.loads(OUT.read_text()) if OUT.exists() else {"holidays": []}
    years = sorted({h[:4] for h in new})
    zer = {}
    try:
        zer = {k: v for k, v in zerodha_page().items() if k[:4] not in years}
    except Exception as e:  # noqa: BLE001
        print("zerodha page not read:", e)
    hol = sorted(set(old.get("holidays", [])) | set(new) | set(zer))
    out = {"source": f"NSE holiday-master (trading holidays, equity + F&O), pulled {datetime.now().date()}; earlier dates observed from bhavcopy gaps; 2026-12-25 confirmed by NSE",
           "calendar_years_from_nse": years,
           "pending": "Add the next calendar when NSE publishes it (run this script in December). Weekend dates in the list are harmless. Special sessions (Muhurat) are in special_sessions.json.",
           "zerodha_years": sorted({k[:4] for k in zer}),
           "zerodha_note": "Years listed in zerodha_years come from Zerodha's holiday page (NSE rows) because NSE had not published them; the next fetch replaces them when NSE does.",
           "names": {k: new[k] for k in sorted(new)} | {k: zer[k] + " (zerodha)" for k in sorted(zer)},
           "holidays": hol}
    if "--dry" in sys.argv:
        print(json.dumps(out, indent=1)[:2000]); return
    OUT.write_text(json.dumps(out, indent=1))
    print(f"wrote {OUT}: {len(hol)} dates, NSE years {years}")


if __name__ == "__main__":
    main()
