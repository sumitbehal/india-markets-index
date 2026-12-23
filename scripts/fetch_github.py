"""Pull this week's market data into run/ for scripts/weekly.py. Runs on GitHub Actions (or anywhere with internet).

Writes the same files the Claude runbook produced:
  run/snap_now.json, run/snap_prev_month.json, run/snap_prev_year.json  NSE index closes + P/E (niftyindices.com)
  run/nifty_daily.json                                                   Nifty 50 daily closes, last 12 months
  run/yahoo.json                                                         Sensex, S&P 500, Nasdaq, USD/INR, gold, Brent, US top caps
  run/stocks.json                                                        Nifty 500 breadth, sectors, market-cap clubs, India top 5
Any source that fails is skipped (weekly.py keeps last week's values) and noted in run/log.txt.
"""
import json, os, sys, time, statistics as st, datetime as dt, concurrent.futures as cf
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


# ---------------- Yahoo Finance ----------------
YS = requests.Session()
YS.headers.update(UA)
CRUMB = None


def y_crumb():
    global CRUMB
    if CRUMB:
        return CRUMB
    try:
        YS.get("https://fc.yahoo.com", timeout=20)
    except Exception:
        pass
    for host in ["query1", "query2"]:
        r = YS.get(f"https://{host}.finance.yahoo.com/v1/test/getcrumb", timeout=20)
        if r.ok and r.text and "<" not in r.text:
            CRUMB = r.text.strip()
            return CRUMB
    raise RuntimeError("no Yahoo crumb")


def y_chart(sym, rng="6mo"):
    for t in range(3):
        try:
            r = YS.get(f"https://query{1 + t % 2}.finance.yahoo.com/v8/finance/chart/{requests.utils.quote(sym)}",
                       params={"range": rng, "interval": "1d"}, timeout=25)
            R = r.json()["chart"]["result"][0]
            c = R["indicators"]["quote"][0]["close"]
            return [((dt.datetime.utcfromtimestamp(ts) + dt.timedelta(hours=6)).date().isoformat(), v) for ts, v in zip(R["timestamp"], c) if v is not None]
        except Exception:
            time.sleep(1 + 2 * t)
    return None


def y_quotes(syms):
    out = {}
    cr = y_crumb()
    for i in range(0, len(syms), 50):
        part = syms[i:i + 50]
        for t in range(3):
            try:
                r = YS.get("https://query1.finance.yahoo.com/v7/finance/quote", params={"symbols": ",".join(part), "crumb": cr}, timeout=30)
                for x in r.json()["quoteResponse"]["result"]:
                    if x.get("marketCap"):
                        out[x["symbol"]] = x["marketCap"]
                break
            except Exception:
                time.sleep(2 + 2 * t)
    return out


def pull_yahoo():
    S = {"sensex": "^BSESN", "sp500": "^GSPC", "nasdaq": "^IXIC", "usdinr": "INR=X", "gold_usd": "GC=F", "brent": "BZ=F"}
    out = {"daily": {}}
    for k, sym in S.items():
        h = y_chart(sym)
        if not h:
            log(f"Yahoo {sym}: failed")
            continue
        m = {}
        for d, v in h:
            m[d[:7]] = [d, round(v, 2)]
        out["daily"][k] = list(m.values())
    try:
        caps = y_quotes("AAPL,MSFT,NVDA,GOOGL,AMZN,META,AVGO,TSLA,BRK-B,LLY,WMT,JPM,V,ORCL".split(","))
        out["us_caps"] = sorted([[s, round(v / 1e9)] for s, v in caps.items()], key=lambda x: -x[1])
    except Exception as e:
        log(f"Yahoo US caps: {e}")
    save("yahoo.json", out)
    log(f"Yahoo: {', '.join(out['daily'])}" + (" + US caps" if out.get("us_caps") else ""))


# ---------------- per-stock stats ----------------
DEF = ["HAL", "BEL", "BDL", "MAZDOCK", "COCHINSHIP", "GRSE", "BEML", "DATAPATTNS", "SOLARINDS", "ZENTEC", "MTARTECH"]


def ni_csv(f):
    r = NI.get("https://www.niftyindices.com/IndexConstituent/" + f, timeout=30)
    lines = r.text.strip().splitlines()[1:]
    return [l.split(",") for l in lines if l.count(",") >= 2]


def med(a):
    return st.median(a) if a else None


def pull_stocks():
    a, t = ni_csv("ind_nifty500list.csv"), ni_csv("ind_niftytotalmarket_list.csv")
    if len(a) < 450:
        raise RuntimeError(f"Nifty 500 list has {len(a)} rows")
    ind = {r[2]: r[1] for r in t + a}
    n5 = [r[2] for r in a]
    allsyms = sorted(set(ind))
    caps = {k.replace(".NS", ""): round(v / 1e7) for k, v in y_quotes([s + ".NS" for s in allsyms]).items()}
    H = {}
    with cf.ThreadPoolExecutor(8) as ex:
        for s, h in zip(n5, ex.map(lambda s: y_chart(s + ".NS", "2y"), n5)):
            if h:
                H[s] = h
    cnt = {}
    for h in H.values():
        cnt[h[-1][0]] = cnt.get(h[-1][0], 0) + 1
    asof = max(cnt, key=cnt.get)
    yA = (dt.date.fromisoformat(asof) - dt.timedelta(days=365)).isoformat()
    ys, mon = f"{int(asof[:4]) - 1}-12-31", asof[:7]
    stt, n200, a200, n252, hi, lo = {}, 0, 0, 0, 0, 0
    for s in n5:
        h = H.get(s)
        if not h or h[-1][0] != asof:
            continue
        c = [v for _, v in h]
        last, o = c[-1], {}
        bi = max((i for i, (d, _) in enumerate(h) if d <= yA), default=None)
        if bi is not None and h[0][0] <= yA:
            o["r1"] = (last / c[bi] - 1) * 100
        yi = max((i for i, (d, _) in enumerate(h) if d <= ys), default=None)
        if yi is not None:
            o["ytd"] = (last / c[yi] - 1) * 100
        if len(c) >= 200:
            n200 += 1
            a200 += last > sum(c[-200:]) / 200
        if len(c) >= 253:
            n252 += 1
            H1 = L1 = False
            for i, (d, v) in enumerate(h):
                if i >= 252 and d.startswith(mon):
                    w = c[i - 252:i]
                    H1 |= v > max(w)
                    L1 |= v < min(w)
            hi += H1
            lo += L1
        stt[s] = o
    by = {}
    for s in n5:
        if s in stt and "r1" in stt[s]:
            by.setdefault(ind[s], []).append(stt[s]["r1"])
    by["Defence*"] = [stt[s]["r1"] for s in DEF if s in stt and "r1" in stt[s]]
    r1 = [o["r1"] for o in stt.values() if "r1" in o]
    sec = sorted([[n, round(med(v), 1), len(v), round(sum(x > 0 for x in v) / len(v) * 100)] for n, v in by.items() if len(v) >= 10], key=lambda x: -x[1])
    E = [-1e9, -40, -20, 0, 20, 50, 100, 1e9]
    buckets = [sum(E[i] <= x < E[i + 1] for x in r1) for i in range(7)]
    cv = list(caps.values())
    top = sorted(caps.items(), key=lambda x: -x[1])[:8]
    ytd = sorted([[s, round(o["ytd"], 1)] for s, o in stt.items() if "ytd" in o], key=lambda x: -x[1])
    dy = med([stt[s]["ytd"] for s in DEF if s in stt and "ytd" in stt[s]])
    out = {"asof": asof, "histories": len(H), "quotes": len(cv),
           "breadth": [round(a200 / n200 * 100, 1), n200, hi, lo, n252],
           "sectors": {"sec": sec, "n": len(r1), "median": round(med(r1), 1), "up": sum(x > 0 for x in r1), "buckets": buckets, "asof": asof},
           "mcap": {"c1l": sum(v >= 1e5 for v in cv), "c50k": sum(v >= 5e4 for v in cv), "c10k": sum(v >= 1e4 for v in cv), "total": sum(cv)},
           "top": [list(x) for x in top], "defence_ytd": None if dy is None else round(dy, 1), "ytd_best": ytd[:10], "ytd_worst": ytd[-10:][::-1]}
    if len(cv) < 600:  # too few market caps: don't publish club counts or top 5 from a partial pull
        out.pop("mcap")
        out.pop("top")
    save("stocks.json", out)
    log(f"Stocks: {len(H)} histories, {len(cv)} market caps, as of {asof}")


if __name__ == "__main__":
    for name, fn in [("NSE indices", pull_nse), ("Yahoo", pull_yahoo), ("Stock stats", pull_stocks)]:
        try:
            fn()
        except Exception as e:
            log(f"{name} FAILED: {e}")
    open(os.path.join(RUN, "log.txt"), "w").write("\n".join(LOG) + "\n")
