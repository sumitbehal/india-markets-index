"""India Market Index weekly update.

Reads data/series.json (the source of truth) plus whatever pulls exist in run/:
  snap_now.json, snap_prev_month.json, snap_prev_year.json   NSE connector get_index_snapshot (all indices)
  nifty_daily.json                                           NSE connector get_index_history, Nifty 50, 12 months
  yahoo.json                                                 output of src/yahoo.js
  stocks.json                                                output of src/stocks.js
  manual.json                                                hand-collected official figures (see RUNBOOK.md)
Merges them, recomputes every derived series and note, then writes data/series.json and index.html.
Missing files are skipped. Prints a short change log.
"""
import json, os, sys, math, datetime as dt, statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
D = json.load(open("data/series.json"))
S = {s["id"]: s for s in D["series"]}
BEFORE = {k: (list(s["points"][-1]) if s["points"] else None) for k, s in S.items()}
LOG = []


def J(f):
    p = os.path.join("run", f)
    if not os.path.exists(p):
        return None
    t = open(p).read().strip()
    if t.startswith('"'):  # a JSON string holding JSON (browser tool output)
        t = json.loads(t)
    return json.loads(t)


snap_now, snap_pm, snap_py = J("snap_now.json"), J("snap_prev_month.json"), J("snap_prev_year.json")
nd, yh, sk, man = J("nifty_daily.json"), J("yahoo.json"), J("stocks.json"), J("manual.json")
MANUAL_FILE = "data/manual.json"  # figures added by the monthly Claude task; merged once, then cleared
if not man and os.path.exists(MANUAL_FILE):
    man = json.load(open(MANUAL_FILE)) or None

cands = [x for x in [snap_now and snap_now.get("date"), sk and sk.get("asof"), nd and nd.get("to_date")] if x]
ASOF = max(cands) if cands else D.get("asof", dt.date.today().isoformat())  # no fresh pulls: keep the last as-of date
if man and man.get("asof"):
    ASOF = max(ASOF, man["asof"])


def me(ym):
    y, m = map(int, ym.split("-"))
    return (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()


CAL = lambda sid: sid.startswith("ipo") or sid.startswith("mcap")


def key(s, d):
    if s["freq"] == "yearly":
        if CAL(s["id"]):
            return d[:4]
        y, m = int(d[:4]), int(d[5:7])
        return "FY" + str(y if m <= 3 else y + 1) + ("" if d[5:] == "03-31" else "ytd")
    return d[:7]


def stamp(s, d):
    if s["freq"] == "yearly":
        return d
    return d if d[:7] == ASOF[:7] else me(d[:7])


def put(sid, d, v, multi=None):
    if v is None or sid not in S:
        return
    s = S[sid]
    pts = s["points"] if multi is None else next(m[1] for m in s["multi"] if m[0] == multi)
    k, d2 = key(s, d), stamp(s, d)
    # a completed FY replaces its own YTD bar
    if s["freq"] == "yearly" and not CAL(sid) and d[5:] == "03-31":
        pts[:] = [p for p in pts if key(s, p[0]) != k + "ytd"]
    for p in pts:
        if key(s, p[0]) == k:
            p[0], p[1] = d2, v
            break
    else:
        pts.append([d2, v])
    pts.sort(key=lambda p: p[0])
    if multi is not None and s["multi"][0][0] == multi:
        s["points"] = pts


def mmap(sid):  # {YYYY-MM: value}
    return {p[0][:7]: p[1] for p in S[sid]["points"]}


def from_map(m, nd=2):
    return sorted([[min(me(k), ASOF), round(v, nd)] for k, v in m.items() if v is not None])


def idx(snap):
    return {i["indexName"].lower(): i for i in snap.get("indices", [])} if snap else {}


# ---------- 1. NSE index snapshots ----------
NSE = {"nifty50": "nifty 50", "nifty500": "nifty 500", "banknifty": "nifty bank", "niftyit": "nifty it",
       "mid150": "nifty midcap 150", "small250": "nifty smallcap 250", "vix": "india vix"}
for snap in [snap_pm, snap_now]:
    I = idx(snap)
    if not I:
        continue
    d = snap["date"]
    for sid, nm in NSE.items():
        if nm in I:
            put(sid, d, round(I[nm]["close"], 2))
    if "nifty 50" in I and I["nifty 50"].get("pe"):
        put("nifty_pe", d, round(I["nifty 50"]["pe"], 2))
if snap_now:
    LOG.append(f"NSE snapshot {snap_now['date']}")

# sector heatmap, current calendar year, from year-end snapshot to now
HEATK = {"nifty": "nifty 50", "n500": "nifty 500", "mid150": "nifty midcap 150", "small250": "nifty smallcap 250",
         "bank": "nifty bank", "it": "nifty it", "pharma": "nifty pharma", "fmcg": "nifty fmcg", "auto": "nifty auto",
         "metal": "nifty metal", "realty": "nifty realty", "energy": "nifty energy", "psubank": "nifty psu bank",
         "infra": "nifty infrastructure"}
if snap_now and snap_py:
    A, B, yr = idx(snap_now), idx(snap_py), snap_now["date"][:4]
    if snap_py["date"][:4] == str(int(yr) - 1):
        for k, nm in HEATK.items():
            if nm in A and nm in B:
                D["heat"]["sector_years"].setdefault(k, {})[yr] = round((A[nm]["close"] / B[nm]["close"] - 1) * 100, 1)

# ---------- 2. Nifty daily history: drawdown, volatility, 1-year return, weekly hero ----------
if nd and nd.get("data"):
    daily = sorted([(r["date"], r["close"]) for r in nd["data"] if r.get("close")])
    M = D.setdefault("meta", {})
    ath = M.setdefault("nifty_ath", {"v": 0, "d": "1990-01-01", "prev": 0})
    last_d, last_c = daily[-1]
    for i, (d, c) in enumerate(daily):  # month-end closes in the window
        if i + 1 == len(daily) or daily[i + 1][0][:7] != d[:7]:
            put("nifty50", d, round(c, 2))
    run_max, recent = 0, sorted({d[:7] for d, _ in daily})[-2:]
    for i, (d, c) in enumerate(daily):
        run_max = max(run_max, c)
        if c > ath["v"]:
            ath.update(prev=ath["v"], v=c, d=d)
        if (i + 1 == len(daily) or daily[i + 1][0][:7] != d[:7]) and d[:7] in recent:
            peak = max(run_max, ath["v"] if ath["d"] <= d else ath["prev"])
            put("drawdown", d, round((c / peak - 1) * 100, 2))
    rets = [daily[i][1] / daily[i - 1][1] - 1 for i in range(1, len(daily))]
    if len(rets) > 200:
        put("vol1y", last_d, round(st.pstdev(rets) * math.sqrt(252) * 100, 2))
    put("ret1y", last_d, round((last_c / daily[0][1] - 1) * 100, 1))
    # weekly hero: last close of each ISO week
    wk = D["nifty_weekly"]
    wkey = lambda d: dt.date.fromisoformat(d).isocalendar()[:2]
    lastk = wkey(wk[-1][0])
    weeks = {}
    for d, c in daily:
        weeks[wkey(d)] = (d, round(c))
    for k2 in sorted(weeks):
        if k2 == lastk:
            wk[-1] = list(weeks[k2])
        elif k2 > lastk:
            wk.append(list(weeks[k2]))
    LOG.append(f"Nifty daily to {last_d}")

# ---------- 3. Yahoo: Sensex, S&P 500, Nasdaq, rupee, gold, Brent, US top 5 ----------
if yh:
    dly = yh.get("daily", {})
    month_last = {}
    for k, arr in dly.items():
        if isinstance(arr, list):
            m = {}
            for d, v in arr:
                m[d[:7]] = (d, v)
            month_last[k] = m
    YM = {"sensex": ("sensex", 2), "sp500": ("us_sp500", 0), "nasdaq": ("us_nasdaq", 0), "usdinr": ("usdinr", 2), "brent": ("brent", 2)}
    for k, (sid, r) in YM.items():
        for ym, (d, v) in month_last.get(k, {}).items():
            put(sid, d, round(v, r) if r else round(v))
    g, fx = month_last.get("gold_usd", {}), month_last.get("usdinr", {})
    for ym in g:
        if ym in fx:
            put("gold_inr", g[ym][0], round(g[ym][1] * fx[ym][1] / 31.1035 * 10))
    US = {"AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "GOOGL": "Alphabet", "AMZN": "Amazon", "META": "Meta",
          "AVGO": "Broadcom", "TSLA": "Tesla", "BRK-B": "Berkshire Hathaway", "LLY": "Eli Lilly", "WMT": "Walmart",
          "JPM": "JPMorgan", "V": "Visa", "ORCL": "Oracle"}
    if isinstance(yh.get("us_caps"), list) and len(yh["us_caps"]) >= 5:
        top = [[US.get(s, s), v] for s, v in yh["us_caps"][:5]]
        s = S["us_top5"]
        s["rank"], s["points"] = top, [[ASOF, top[0][1]]]
        s["subtitle"] = "Market value · US$ trillion · " + dt.date.fromisoformat(ASOF).strftime("%-d %b %Y")
        s["note"] = f"Together worth ${sum(v for _, v in top) / 1000:.1f} trillion"
    LOG.append("Yahoo prices")

# ---------- 4. Per-stock stats: breadth, sectors, market-cap clubs, India top 5 ----------
IN = {"RELIANCE": "Reliance", "HDFCBANK": "HDFC Bank", "BHARTIARTL": "Bharti Airtel", "ICICIBANK": "ICICI Bank", "SBIN": "SBI",
      "TCS": "TCS", "BAJFINANCE": "Bajaj Finance", "LT": "L&T", "HINDUNILVR": "HUL", "INFY": "Infosys", "LICI": "LIC", "ITC": "ITC",
      "KOTAKBANK": "Kotak Bank", "SUNPHARMA": "Sun Pharma", "HCLTECH": "HCLTech", "MARUTI": "Maruti", "AXISBANK": "Axis Bank",
      "M&M": "M&M", "ULTRACEMCO": "UltraTech", "NTPC": "NTPC", "ADANIENT": "Adani Enterprises", "ADANIPORTS": "Adani Ports"}
if sk and isinstance(sk, dict) and sk.get("histories", 0) > 400:
    a = sk["asof"]
    b = sk["breadth"]
    put("breadth200", a, b[0])
    put("hilo", a, b[2] - b[3])
    D["sectors"] = sk["sectors"]
    if sk.get("mcap"):
        m = sk["mcap"]
        put("mcap_1l", a, m["c1l"])
        for nm, v in [["₹10k Cr+", m["c10k"]], ["₹50k Cr+", m["c50k"]], ["₹1L Cr+", m["c1l"]]]:
            put("mcap_club", a, v, multi=nm)

    if sk.get("top"):
        top = [[IN.get(s, s), round(v / 100)] for s, v in sk["top"][:5]]
        s = S["in_top5"]
        s["rank"], s["points"] = top, [[a, top[0][1]]]
        s["subtitle"] = "Market value · ₹ lakh crore · " + dt.date.fromisoformat(a).strftime("%-d %b %Y")
        sixth = sk["top"][5]
        s["note"] = f"Together worth ₹{sum(v for _, v in top) / 1000:.2f} lakh crore"
        s["info"] = (f"The five most valuable companies listed in India by market value on {dt.date.fromisoformat(a).strftime('%-d %b %Y')}, "
                     f"from Yahoo Finance quotes of NSE prices. {IN.get(sixth[0], sixth[0])} is sixth at ₹{sixth[1] / 1e5:.2f} lakh crore.")
    if sk.get("defence_ytd") is not None:
        D["heat"]["sector_years"].setdefault("defence", {})[a[:4]] = sk["defence_ytd"]
    D["ytd_leaders"] = {"asof": a, "best": sk.get("ytd_best"), "worst": sk.get("ytd_worst")}
    LOG.append(f"Stock stats {a} ({sk['histories']} stocks)")
elif sk is not None:
    LOG.append("Stock stats skipped: too few stocks returned")

# ---------- 5. Manual official figures ----------
if man:
    for sid, pts in (man.get("points") or {}).items():
        for d, v in pts:
            put(sid, d, v)
    for sid, mm in (man.get("multi") or {}).items():
        for nm, pts in mm.items():
            for d, v in pts:
                put(sid, d, v, multi=nm)
    for sid, r in (man.get("rank") or {}).items():
        S[sid]["rank"] = r
    for fld in ["notes", "subtitles", "info"]:
        for sid, txt in (man.get(fld) or {}).items():
            if sid in S:
                S[sid][{"notes": "note", "subtitles": "subtitle", "info": "info"}[fld]] = txt
    LOG.append("Manual figures: " + ", ".join(sorted(set(list((man.get("points") or {}).keys()) + list((man.get("multi") or {}).keys())))))

# ---------- 6. Derived series ----------
n, fx, au = mmap("nifty50"), mmap("usdinr"), mmap("gold_inr")
S["nifty_usd"]["points"] = from_map({k: n[k] / fx[k] for k in n if k in fx}, 1)
S["nifty_gold"]["points"] = from_map({k: n[k] / (au[k] / 10) for k in n if k in au}, 1)
pe = mmap("nifty_pe")
S["nifty_eps"]["points"] = from_map({k: n[k] / pe[k] for k in n if k in pe}, 0)
sm = mmap("small250")
S["small_vs_nifty"]["points"] = from_map({k: sm[k] / n[k] for k in sm if k in n}, 3)
sp = mmap("us_sp500")
spi = {k: sp[k] * fx[k] for k in sp if k in fx and k >= "2015-01"}
if "2015-01" in n and "2015-01" in spi:
    a1 = from_map({k: n[k] / n["2015-01"] for k in spi if k in n})
    a2 = from_map({k: v / spi["2015-01"] for k, v in spi.items()})
    s = S["nifty_vs_sp"]
    s["multi"] = [["Nifty 50", a1], ["S&P 500 in ₹", a2]]
    s["points"] = a1
    s["note"] = f"₹1 put in Nifty 50 in Jan 2015 is now ₹{a1[-1][1]:.2f}. In the S&P 500 it would be ₹{a2[-1][1]:.2f}."
# 5-year CAGR from month-end closes
r5 = {}
for k, v in n.items():
    y, m = map(int, k.split("-"))
    k5 = f"{y - 5}-{m:02d}"
    if k5 in n:
        r5[k] = ((v / n[k5]) ** 0.2 - 1) * 100
old5 = {p[0][:7]: p for p in S["ret5y"]["points"]}
for k, v in r5.items():
    if k not in old5 or k >= sorted(old5)[-1]:
        put("ret5y", min(me(k), ASOF), round(v, 1))
# monthly Nifty heatmap
nm_ = sorted(n)
for i in range(1, len(nm_)):
    if nm_[i] >= "2010-01":
        D["heat"]["nifty_months"][nm_[i]] = round((n[nm_[i]] / n[nm_[i - 1]] - 1) * 100, 1)
# UPI ticket size
uv, ua = mmap("upi_vol"), mmap("upi_val")
S["upi_ticket"]["points"] = from_map({k: ua[k] * 1e5 * 1e7 / (uv[k] * 1e9) for k in uv if k in ua}, 0)
# rates
gs, rp = S["gsec10"]["points"], S["repo"]["points"]
S["rates"]["multi"] = [["10-year G-sec", gs], ["Repo rate", rp]]
S["rates"]["points"] = gs
S["rates"]["note"] = f"Repo rate {rp[-1][1]:g}%; 10-year G-sec yield {gs[-1][1]:g}% ({dt.date.fromisoformat(gs[-1][0]).strftime('%b %Y')})."
# SIP churn → stoppage ratio; keep the last 12 months of the monthly-flow charts
sc = S["sip_churn"]
for m_ in sc["multi"]:
    m_[1][:] = m_[1][-12:]
sc["points"] = sc["multi"][0][1]
new, stop = dict((p[0], p[1]) for p in sc["multi"][0][1]), dict((p[0], p[1]) for p in sc["multi"][1][1])
S["sip_stop"]["points"] = [[d, round(stop[d] / new[d] * 100, 1)] for d in sorted(new) if d in stop]
S["sip_stop"]["subtitle"] = "Stopped or matured SIPs ÷ new SIPs · % · last 12 months"
sc["subtitle"] = "Registrations per month · lakh · last 12 months"
over = [dt.date.fromisoformat(d).strftime("%b") for d, v in S["sip_stop"]["points"] if v > 100]
lastr = S["sip_stop"]["points"][-1]
sc["note"] = (f"More SIPs stopped than started in {', '.join(over)} " if over else "New SIPs outnumbered stopped ones every month ") + \
             f"(stoppage ratio {lastr[1]}% in {dt.date.fromisoformat(lastr[0]).strftime('%b %Y')})"
f26 = S["fpi_2026"]
f26["points"] = f26["points"][-12:]
f26["title"], f26["subtitle"] = "FPI equity flows by month", "Net buying per month · ₹ crore · last 12 months"
tot = sum(p[1] for p in f26["points"])
f26["note"] = f"Last 12 months: {'−' if tot < 0 else '+'}₹{abs(tot) / 1e5:.2f}L Cr. Latest month is to {dt.date.fromisoformat(f26['points'][-1][0]).strftime('%-d %b')}"
# FII vs DII, completed financial years
fp, di = {p[0]: p[1] for p in S["fpi_fy"]["points"] if p[0][5:] == "03-31"}, {p[0]: p[1] for p in S["dii_fy"]["points"] if p[0][5:] == "03-31"}
ks = sorted(k for k in fp if k in di)[-6:]
S["fii_vs_dii"]["multi"] = [["Domestic (DII)", [[k, di[k]] for k in ks]], ["Foreign (FPI)", [[k, fp[k]] for k in ks]]]
S["fii_vs_dii"]["points"] = S["fii_vs_dii"]["multi"][0][1]
# auto notes
pv = [p[1] for p in S["nifty_pe"]["points"][-120:]]
cur = pv[-1]
S["nifty_pe"]["note"] = f"10-yr median {st.median(pv):.1f}x. Today is cheaper than {round(sum(v > cur for v in pv) / len(pv) * 100)}% of the last 10 years"
mc = S["mcap_1l"]["points"]
S["mcap_1l"]["note"] = f"{mc[0][1]} companies in {mc[0][0][:4]}, {mc[-1][1]} today"
c10 = S["mcap_club"]["multi"][0][1]
S["mcap_club"]["note"] = f"₹10k Cr+ club grew from {c10[0][1]} to {c10[-1][1]} companies since {c10[0][0][:4]}"

# ---------- 7. Write ----------
if man and os.path.exists(MANUAL_FILE):
    json.dump({}, open(MANUAL_FILE, "w"))
D["asof"] = ASOF
D["generated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
json.dump(D, open("data/series.json", "w"), ensure_ascii=False, separators=(",", ":"))
t = open("template.html").read()
open("index.html", "w").write(t.replace("/*DATA*/", json.dumps(D, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))

print("As of", ASOF, "|", "; ".join(LOG))
for k, s in S.items():
    a, b = BEFORE.get(k), s["points"][-1] if s["points"] else None
    if a != b:
        print(f"  {k:18s} {a} -> {b}")
