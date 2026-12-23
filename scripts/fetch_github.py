"""Pull this week's market data into run/ for scripts/weekly.py. Runs on GitHub Actions (or anywhere with internet).

Writes the same files the Claude runbook produced:
  run/snap_now.json, run/snap_prev_month.json, run/snap_prev_year.json  NSE index closes + P/E (niftyindices.com)
  run/nifty_daily.json                                                   Nifty 50 daily closes, last 12 months
  run/yahoo.json                                                         S&P 500, Nasdaq, USD/INR, Brent (from FRED)
Charts that need Yahoo Finance (Sensex, gold, market caps, 500-stock breadth and sectors, top-5 rankings) are refreshed by the
monthly Claude run in a real browser (see claude/RUNBOOK.md), because Yahoo does not allow automated requests from cloud servers.
Any source that fails is skipped (weekly.py keeps last week's values) and noted in run/log.txt.
"""
import json, os, sys, time, datetime as dt
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = os.path.join(ROOT, "run")
os.makedirs(RUN, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}
LOG = []
TODAY = dt.date.today()


def log(m):
    print(m, flush=True)
    LOG.append(m)


def save(name, obj):
    json.dump(obj, open(os.path.join(RUN, name), "w"), separators=(",", ":"))


# ---------------- niftyindices.com ----------------
NI = requests.Session()
NI.headers.update(UA)


def ni_init():
    NI.get("https://www.niftyindices.com/reports/historical-data", timeout=30)


def ni_post(path, name, start, end):
    body = {"cinfo": "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (name, start.strftime("%d-%b-%Y"), end.strftime("%d-%b-%Y"), name)}
    for t in range(3):
        try:
            r = NI.post("https://www.niftyindices.com/BackPage/" + path, json=body, timeout=40,
                        headers={"Content-Type": "application/json; charset=UTF-8", "Referer": "https://www.niftyindices.com/reports/historical-data",
                                 "X-Requested-With": "XMLHttpRequest"})
            j = r.json()
            if isinstance(j, dict) and "d" in j:
                j = json.loads(j["d"])
            return j
        except Exception as e:
            err = e
            time.sleep(2 + 3 * t)
    raise err


def ni_closes(name, start, end):
    """{date: close} for an index, splitting into <1-year chunks."""
    out, s = {}, start
    while s <= end:
        e = min(end, s + dt.timedelta(days=360))
        for r in ni_post("getHistoricaldatatabletoString", name, s, e) or []:
            d = dt.datetime.strptime(r["HistoricalDate"], "%d %b %Y").date().isoformat()
            out[d] = float(str(r["CLOSE"]).replace(",", ""))
        s = e + dt.timedelta(days=1)
    return out


def ni_pe(name, start, end):
    out = {}
    for r in ni_post("getpepbHistoricaldataDBtoString", name, start, end) or []:
        d = dt.datetime.strptime(r["DATE"], "%d %b %Y").date().isoformat()
        out[d] = float(r["pe"])
    return out


# weekly.py names (lower case) -> niftyindices names
INDICES = {"nifty 50": "NIFTY 50", "nifty 500": "NIFTY 500", "nifty bank": "NIFTY BANK", "nifty it": "NIFTY IT",
           "nifty midcap 150": "NIFTY MIDCAP 150", "nifty smallcap 250": "NIFTY SMALLCAP 250", "india vix": "INDIA VIX",
           "nifty pharma": "NIFTY PHARMA", "nifty fmcg": "NIFTY FMCG", "nifty auto": "NIFTY AUTO", "nifty metal": "NIFTY METAL",
           "nifty realty": "NIFTY REALTY", "nifty energy": "NIFTY ENERGY", "nifty psu bank": "NIFTY PSU BANK",
           "nifty infrastructure": "NIFTY INFRASTRUCTURE"}


def pull_nse():
    ni_init()
    py_end = dt.date(TODAY.year - 1, 12, 31)
    pm_end = TODAY.replace(day=1) - dt.timedelta(days=1)
    start = dt.date(TODAY.year - 1, 12, 15)
    series = {}
    for k, nm in INDICES.items():
        try:
            series[k] = ni_closes(nm, start if k != "nifty 50" else TODAY - dt.timedelta(days=372), TODAY)
            time.sleep(0.7)
        except Exception as e:
            log(f"niftyindices {nm}: {e}")
    if "nifty 50" not in series or not series["nifty 50"]:
        raise RuntimeError("no Nifty 50 data from niftyindices")
    pe = {}
    try:
        pe = ni_pe("NIFTY 50", pm_end - dt.timedelta(days=40), TODAY)
    except Exception as e:
        log(f"niftyindices P/E: {e}")

    def snap(on_or_before):
        days = sorted(d for d in series["nifty 50"] if d <= on_or_before.isoformat())
        if not days:
            return None
        d = days[-1]
        rows = []
        for k, m in series.items():
            ds = [x for x in m if x <= d]
            if ds:
                row = {"indexName": k.title() if k != "india vix" else "India VIX", "close": m[max(ds)]}
                if k == "nifty 50" and d in pe:
                    row["pe"] = pe[d]
                rows.append(row)
        return {"date": d, "indices": rows}

    save("snap_now.json", snap(TODAY))
    if (s := snap(pm_end)):
        save("snap_prev_month.json", s)
    if (s := snap(py_end)) and s["date"][:4] == str(TODAY.year - 1):
        save("snap_prev_year.json", s)
    n = series["nifty 50"]
    ds = sorted(d for d in n if d > (TODAY - dt.timedelta(days=366)).isoformat())
    save("nifty_daily.json", {"index": "Nifty 50", "to_date": ds[-1], "data": [{"date": d, "close": n[d]} for d in ds]})
    log(f"NSE indices to {ds[-1]} ({len(series)} indices)")


def pull_fred():
    """US indices, rupee and Brent from FRED (St. Louis Fed), which publishes them as plain CSV."""
    S = {"sp500": "SP500", "nasdaq": "NASDAQCOM", "usdinr": "DEXINUS", "brent": "DCOILBRENTEU"}
    out = {"daily": {}}
    start = (TODAY - dt.timedelta(days=200)).isoformat()
    for k, sid in S.items():
        try:
            r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid, "cosd": start}, headers=UA, timeout=40)
            m = {}
            for line in r.text.strip().splitlines()[1:]:
                d, v = line.split(",")[:2]
                if v not in ("", "."):
                    m[d[:7]] = [d, round(float(v), 2)]
            if m:
                out["daily"][k] = list(m.values())
            else:
                log(f"FRED {sid}: empty")
        except Exception as e:
            log(f"FRED {sid}: {e}")
    save("yahoo.json", out)  # same format weekly.py reads for these prices
    log(f"FRED: {', '.join(out['daily'])}")


if __name__ == "__main__":
    for name, fn in [("NSE indices", pull_nse), ("FRED", pull_fred)]:
        try:
            fn()
        except Exception as e:
            log(f"{name} FAILED: {e}")
    open(os.path.join(RUN, "log.txt"), "w").write("\n".join(LOG) + "\n")
