"""Build data/series.json from raw pulls (Yahoo, niftyindices, NPCI, FRED, NSDL) + hand-entered official figures."""
import json, csv, os, datetime as dt
R = lambda f: json.load(open(f"raw/{f}"))
def me(ym):  # month-end date string
    y, m = map(int, ym.split("-")); d = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    return min(d, dt.date(2026, 12, 22)).isoformat()
def from_list(start, vals):
    y, m = map(int, start.split("-")); out = []
    for v in vals:
        out.append([me(f"{y}-{m:02d}"), v]); m += 1
        if m > 12: y, m = y + 1, 1
    return out
def from_map(d): return sorted([[me(k), v] for k, v in d.items() if v is not None])
S = []
def add(group, id, title, sub, fmt, pts, source, freq="monthly", kind="line", note=None, unit="", multi=None):
    S.append(dict(id=id, group=group, title=title, subtitle=sub, fmt=fmt, unit=unit, points=pts, source=source, freq=freq, kind=kind, note=note, multi=multi))

y = R("yahoo.json"); md = R("macro_dated.json"); pe = R("pe.json"); ns = R("niftystats.json"); br = R("breadth.json")
G = "Stocks"
add(G, "nifty50", "Nifty 50", "Month-end close", "num", from_list(*y["nifty50"]), "NSE via Yahoo Finance")
add(G, "sensex", "Sensex", "Month-end close", "num", from_list(*y["sensex"]), "BSE via Yahoo Finance")
add(G, "nifty500", "Nifty 500", "Broad market · month-end close", "num", from_list(*y["nifty500"]), "NSE via Yahoo Finance")
add(G, "banknifty", "Nifty Bank", "Month-end close", "num", from_list(*y["banknifty"]), "NSE via Yahoo Finance")
add(G, "niftyit", "Nifty IT", "Month-end close", "num", from_list(*y["niftyit"]), "NSE via Yahoo Finance")
add(G, "vix", "India VIX", "Fear gauge · month-end", "dec", from_list(*y["vix"]), "NSE via Yahoo Finance", note="Above 20 = nervous market")
# Nifty in USD and in gold
n = dict((k[:7], v) for k, v in from_list(*y["nifty50"]))
fx, au = md["usdinr"], md["gold"]
add(G, "nifty_usd", "Nifty 50 in US dollars", "Nifty ÷ ₹ per $ · what a foreign investor sees", "dec", from_map({k: round(n[k] / fx[k], 1) for k in n if k in fx}), "Derived: Nifty ÷ USD/INR")
gold_inr = {k: au[k] * fx[k] / 31.1035 * 10 for k in au if k in fx}
add(G, "nifty_gold", "Nifty 50 in grams of gold", "How many grams of gold one Nifty buys", "dec", from_map({k: round(n[k] / (gold_inr[k] / 10), 1) for k in n if k in gold_inr}), "Derived: Nifty ÷ gold price per gram", note="Falling = gold beat Indian stocks")

G = "Stocks"
add(G, "nifty_pe", "Nifty 50 P/E", "Trailing price to earnings · month-end", "x", from_map(pe), "niftyindices.com", note="10-yr median 23.3x. Today is cheaper than 88% of the last 10 years")
add(G, "nifty_eps", "Nifty 50 earnings per share", "Price ÷ P/E · the earnings Nifty is priced on", "num", from_map({k: round(n[k] / pe[k], 0) for k in n if k in pe}), "Derived: Nifty ÷ P/E")

G = "Stocks"
add(G, "breadth200", "Nifty 500 stocks above 200-day average", "% of stocks in a long-term uptrend", "pct", from_map({k: v[0] for k, v in br.items()}), "Computed from daily prices of 500 stocks", note="Below 20% has marked panic lows (Mar-20, Feb-25, Mar-26)")
add(G, "hilo", "New 52-week highs minus lows", "Nifty 500 stocks · during each month", "int", from_map({k: v[2] - v[3] for k, v in br.items()}), "Computed from daily prices of 500 stocks", kind="bar")
add(G, "drawdown", "Nifty fall from all-time high", "% below the previous peak · month-end", "pct", from_map({k: v[0] for k, v in ns.items()}), "Computed from daily Nifty closes", kind="area_neg")
add(G, "ret1y", "Nifty rolling 1-year return", "Price return over the past 12 months", "pct", from_map({k: v[2] for k, v in ns.items()}), "Computed from daily Nifty closes", kind="bar")
add(G, "ret5y", "Nifty rolling 5-year return", "Annualised (CAGR) · price only", "pct", from_map({k: v[3] for k, v in ns.items()}), "Computed from daily Nifty closes")
add(G, "vol1y", "Nifty 1-year volatility", "Annualised std. dev. of daily returns", "pct", from_map({k: v[1] for k, v in ns.items()}), "Computed from daily Nifty closes")

# Hand-entered official figures
G = "Traders & tax"
add(G, "stt", "STT collected by the government", "Securities transaction tax · ₹ crore per financial year", "inr", [["2021-03-31", 16927], ["2022-03-31", 23191], ["2023-03-31", 24960], ["2024-03-31", 34192], ["2025-03-31", 53296], ["2026-03-31", 57522]], "CBDT, Budget documents", freq="yearly", kind="bar", note="FY27 so far: ₹46,840 Cr by 14 Oct, +52% YoY")
add(G, "dtax", "Net direct tax collection", "Income + corporate tax + STT · ₹ lakh crore per FY", "lcr", [["2020-03-31", 10.50], ["2021-03-31", 9.45], ["2022-03-31", 14.12], ["2023-03-31", 16.64], ["2024-03-31", 19.58], ["2025-03-31", 22.26], ["2026-03-31", 23.40]], "CBDT", freq="yearly", kind="bar")
add(G, "gst", "Gross GST collection", "₹ lakh crore per FY", "lcr", [["2019-03-31", 11.77], ["2020-03-31", 12.22], ["2021-03-31", 11.37], ["2022-03-31", 14.83], ["2023-03-31", 18.10], ["2024-03-31", 20.18], ["2025-03-31", 20.55], ["2026-03-31", 22.27]], "GSTN / Ministry of Finance", freq="yearly", kind="bar", note="FY25 onward shown without cess. Nov-26 month: ₹2.17L Cr, +27% YoY")

G = "Investors & flows"
add(G, "demat", "Demat accounts", "NSDL + CDSL · crore", "cr", [["2020-03-31", 4.09], ["2021-03-31", 5.51], ["2022-03-31", 8.97], ["2023-03-31", 11.45], ["2024-03-31", 15.14], ["2025-03-31", 19.24], ["2025-10-31", 21.0], ["2026-03-31", 22.45], ["2026-10-31", 24.40], ["2026-11-30", 24.65]], "SEBI, NSDL, CDSL", freq="monthly")
add(G, "active", "Active NSE clients", "Traded in the past 12 months · crore", "cr", [["2025-01-31", 4.96], ["2025-03-31", 4.92], ["2025-11-30", 4.50], ["2026-03-31", 4.57], ["2026-11-30", 4.69]], "NSE", note="Demat accounts keep rising; active traders don't")
add(G, "sip", "Monthly SIP inflows", "₹ crore per month", "inr", [["2019-12-31", 8518], ["2020-12-31", 8418], ["2021-12-31", 11305], ["2022-12-31", 13573], ["2023-12-31", 17610], ["2024-12-31", 26459], ["2025-11-30", 29445], ["2026-03-31", 32087], ["2026-04-30", 31115], ["2026-09-30", 32490], ["2026-10-31", 32162], ["2026-11-30", 31965]], "AMFI")
add(G, "mf_aum", "Mutual fund AUM", "Industry assets · ₹ lakh crore", "lcr", [["2019-12-31", 26.54], ["2020-12-31", 31.02], ["2021-12-31", 37.72], ["2022-12-31", 39.89], ["2023-12-31", 50.78], ["2024-12-31", 66.93], ["2025-11-30", 80.80], ["2026-10-31", 83.39], ["2026-11-30", 88.89]], "AMFI", note="28.96 Cr folios, 9.99 Cr SIP accounts (Nov-26)")

G = "Traders & tax"
add(G, "fo_loss_share", "F&O traders who lost money", "Individual traders · % loss-making", "pct", [["2022-03-31", 89.0], ["2024-03-31", 91.1], ["2025-03-31", 90.9], ["2026-03-31", 87.7]], "SEBI studies", freq="yearly", kind="bar")
add(G, "fo_losses", "F&O losses by individuals", "Aggregate net loss · ₹ crore per FY", "inr", [["2022-03-31", 40824], ["2023-03-31", 65747], ["2024-03-31", 74812], ["2025-03-31", 111788], ["2026-03-31", 91685]], "SEBI studies", freq="yearly", kind="bar", note="FY26 average loss: ₹1.17 lakh per trader")
add(G, "fo_stt", "STT paid by F&O traders", "FY26 · ₹ crore · options vs futures", "inr", [["2026-03-31", 27695]], "SEBI", freq="yearly", kind="rank", note="Options trades paid ₹19,802 Cr of the ₹27,695 Cr, 72% of the total")
S[-1]["rank"] = [["Options", 19802], ["Futures", 7893]]; S[-1]["nolead"] = True

G = "Investors & flows"
add(G, "fpi_fy", "Foreign investors (FPI) in Indian stocks", "Net equity buying · ₹ crore per FY", "inr", [["2016-03-31", -14172], ["2017-03-31", 55703], ["2018-03-31", 25635], ["2019-03-31", -88], ["2020-03-31", 6153], ["2021-03-31", 274032], ["2022-03-31", -140010], ["2023-03-31", -37632], ["2024-03-31", 208212], ["2025-03-31", -127041], ["2026-03-31", -180832], ["2026-12-22", 25478]], "NSDL", freq="yearly", kind="bar", note="Last bar: FY27 to 22 Dec")
fpi26 = [-35962, 22615, -117775, -60847, -32963, -49340, 20200, 29631, -35861, -34843, 156489, 33013]
add(G, "fpi_2026", "FPI equity flows in 2026", "Net buying per month · ₹ crore", "inr", from_list("2026-01", fpi26), "NSDL", kind="bar", note="2026 total: −₹1.06L Cr. Dec is to the 22nd")
add(G, "dii_fy", "Domestic institutions (DII) in Indian stocks", "Net equity buying · ₹ crore per FY", "inr", [["2022-03-31", 210000], ["2023-03-31", 260000], ["2024-03-31", 206000], ["2025-03-31", 571959], ["2026-03-31", 843206]], "NSE/BSE via SEBI, Ventura", freq="yearly", kind="bar", note="FY26 record ₹8.4L Cr: DIIs now own 21% of Nifty 500 vs FIIs 17%")

G = "IPOs"
add(G, "ipo_count", "Mainboard IPOs listed", "Per calendar year", "int", [["2022-12-31", 38], ["2023-12-31", 59], ["2024-12-31", 90], ["2025-12-31", 104], ["2026-12-15", 120]], "NSE/BSE", freq="yearly", kind="bar")
add(G, "ipo_listing_median", "Median listing-day gain", "Mainboard IPOs · vs issue price", "pct", [["2022-12-31", 5.4], ["2023-12-31", 20.8], ["2024-12-31", 21.0], ["2025-12-31", 5.4], ["2026-12-15", 6.6]], "NSE/BSE", freq="yearly", kind="bar")
add(G, "ipo_winrate", "IPOs listing in profit", "% of mainboard IPOs", "pct", [["2022-12-31", 60.5], ["2023-12-31", 86.4], ["2024-12-31", 78.9], ["2025-12-31", 67.3], ["2026-12-15", 69.2]], "NSE/BSE", freq="yearly", kind="bar")

G = "Economy"
add(G, "usdinr", "Rupee vs dollar", "₹ per US$ · month-end", "dec", from_map(md["usdinr"]), "Yahoo Finance", note="Weaker rupee = line going up")
add(G, "gold_inr", "Gold in rupees", "₹ per 10 grams (COMEX × USD/INR, ex-duty)", "inr0", from_map({k: round(v) for k, v in gold_inr.items()}), "Derived: COMEX gold × USD/INR")
add(G, "brent", "Brent crude", "US$ per barrel · month-end", "usd", from_map(md["brent"]), "Yahoo Finance")
f = R("fred.json")
add(G, "gsec10", "10-year G-sec yield", "% · monthly average", "pct2", from_list(*f["gsec10"]), "OECD via FRED")
add(G, "repo", "RBI repo rate", "Policy rate · %", "pct2", [["2019-01-31", 6.5], ["2019-02-28", 6.25], ["2019-04-30", 6.0], ["2019-06-30", 5.75], ["2019-08-31", 5.40], ["2019-10-31", 5.15], ["2020-03-31", 4.40], ["2020-05-31", 4.0], ["2022-05-31", 4.40], ["2022-06-30", 4.90], ["2022-08-31", 5.40], ["2022-09-30", 5.90], ["2022-12-31", 6.25], ["2023-02-28", 6.50], ["2025-02-28", 6.25], ["2025-04-30", 6.0], ["2025-06-30", 5.50], ["2025-12-31", 5.25], ["2026-10-31", 5.50], ["2026-12-22", 6.0]], "RBI", kind="step", note="Hiked 50 bps to 6% on 4 Dec 2026")
add(G, "cpi", "Retail inflation (CPI)", "% year on year", "pct", [["2025-10-31", 0.25], ["2025-11-30", 0.71], ["2026-01-31", 2.74], ["2026-02-28", 3.21], ["2026-09-30", 5.54], ["2026-10-31", 6.09], ["2026-11-30", 6.17]], "MoSPI", note="New 2024 base. Food inflation 9.04% in Nov-26")

G = "Economy"
upi = R("upi.json")
def num(s): return float(s.replace(",", "").strip())
add(G, "upi_vol", "UPI transactions", "Per month · billion", "bn", sorted([[me(dt.datetime.strptime(k, "%B-%Y").strftime("%Y-%m")), round(num(v[0]) / 1000, 2)] for k, v in upi.items()]), "NPCI")
add(G, "upi_val", "UPI value", "Per month · ₹ lakh crore", "lcr", sorted([[me(dt.datetime.strptime(k, "%B-%Y").strftime("%Y-%m")), round(num(v[1]) / 1e5, 2)] for k, v in upi.items()]), "NPCI")

# ---- new series
sec = R("sec.json"); il = R("ipo_life.json")
G = "Stocks"
add(G, "mid150", "Nifty Midcap 150", "Month-end close", "num", from_map(sec["mid150"]), "NSE via Yahoo Finance")
add(G, "small250", "Nifty Smallcap 250", "Month-end close", "num", from_map(sec["small250"]), "NSE via Yahoo Finance")
sm = {k: round(sec["small250"][k] / n[k], 3) for k in sec["small250"] if k in n}
add(G, "small_vs_nifty", "Smallcaps vs Nifty", "Smallcap 250 ÷ Nifty 50 · rising = smallcaps winning", "dec", from_map(sm), "Derived from NSE indices")
spi = {k: sec["sp500"][k] * fx[k] for k in sec["sp500"] if k in fx and k >= "2015-01"}
b0n, b0s = n["2015-01"], spi["2015-01"]
add(G, "nifty_vs_sp", "Nifty 50 vs S&P 500, in rupees", "₹1 invested in Jan 2015 · price only", "dec",
    from_map({k: round(n[k] / b0n, 2) for k in spi if k in n}), "Yahoo Finance, derived", note="₹1 put in Nifty 50 in Jan 2015 is now ₹2.89. In the S&P 500 it would be ₹5.53.", multi=[["Nifty 50", from_map({k: round(n[k] / b0n, 2) for k in spi if k in n})], ["S&P 500 in ₹", from_map({k: round(v / b0s, 2) for k, v in spi.items()})]])
G = "IPOs"
yrs = ["2021", "2022", "2023", "2024", "2025"]
add(G, "ipo_below_1y", "IPOs below issue price after 1 year", "% of mainboard IPOs, by listing year", "pct", [[f"{y}-12-31", il[y]["c12_below"]] for y in yrs], "NSE", freq="yearly", kind="bar", note=f"All years: {il['all']['c12_below']}% below issue price 12 months after listing")
add(G, "ipo_below_now", "IPOs below issue price today", "% of mainboard IPOs, by listing year", "pct", [[f"{y}-12-31", il[y]["now_below"]] for y in yrs + ["2026"]], "NSE", freq="yearly", kind="bar", note=f"{il['all']['now_below']}% of all 421 listed IPOs since 2021 trade below their issue price")
add(G, "ipo_med_now", "Median IPO return since issue", "Issue price to 15 Dec 2026, by listing year", "pct", [[f"{y}-12-31", il[y]["now_med"]] for y in yrs + ["2026"]], "NSE", freq="yearly", kind="bar")
G = "Investors & flows"
fd = {"2022-03-31": (-140010, 210000), "2023-03-31": (-37632, 260000), "2024-03-31": (208212, 206000), "2025-03-31": (-127041, 571959), "2026-03-31": (-180832, 843206)}
add(G, "fii_vs_dii", "Foreign vs domestic money", "Net equity buying · ₹ crore per FY", "inr", [[k, v[1]] for k, v in fd.items()], "NSDL, NSE/BSE", freq="yearly", kind="bar",
    multi=[["Domestic (DII)", [[k, v[1]] for k, v in fd.items()]], ["Foreign (FPI)", [[k, v[0]] for k, v in fd.items()]]], note="FY26: DIIs bought ₹8.4L Cr while FPIs sold ₹1.8L Cr")
G = "Economy"
uv = {k[:7]: v for k, v in [[p[0], p[1]] for p in S[[s["id"] for s in S].index("upi_vol")]["points"]]}
ua = {k[:7]: v for k, v in [[p[0], p[1]] for p in S[[s["id"] for s in S].index("upi_val")]["points"]]}
add(G, "upi_ticket", "Average UPI payment", "₹ per transaction", "inr0", from_map({k: round(ua[k] * 1e5 * 1e7 / (uv[k] * 1e9)) for k in uv if k in ua}), "Derived from NPCI", note="Smaller payments = UPI spreading to everyday spends")
rp = S[[s["id"] for s in S].index("repo")]["points"]; gs = S[[s["id"] for s in S].index("gsec10")]["points"]
add(G, "rates", "Repo rate vs 10-year yield", "% · policy rate and long-term bond yield", "pct2", gs, "RBI, OECD via FRED", note="RBI hiked to 6% in Dec 2026; the 10-year yield sits at 7.28%.", multi=[["10-year G-sec", gs], ["Repo rate", rp]])
# ---- market cap clubs, SIP churn, precious-metal ETFs
mc = {"2015":(27,52,165,11147787),"2016":(24,54,175,11531451),"2017":(34,75,237,16274283),"2018":(31,66,215,14658433),"2019":(31,64,214,15103265),"2020":(31,77,245,17893891),"2021":(50,99,321,25000962),"2022":(49,111,325,26420638),"2023":(76,155,420,34228810),"2024":(98,185,498,41065484),"2025":(112,205,516,44582112),"2026":(114,203,518,44606051)}
dts = lambda y: "2026-12-22" if y == "2026" else f"{y}-12-31"
G = "Stocks"
add(G, "mcap_1l", "Companies worth ₹1 lakh crore or more", "Count at each year-end", "int", [[dts(y), v[0]] for y, v in mc.items()], "Yahoo Finance, Nifty Total Market stocks", freq="yearly", kind="bar", note="27 companies in 2015, 114 today")
add(G, "mcap_club", "India's market-cap clubs", "Number of companies above each size, at year-end", "int", [[dts(y), v[2]] for y, v in mc.items()], "Yahoo Finance, Nifty Total Market stocks", freq="yearly",
    multi=[["₹10k Cr+", [[dts(y), v[2]] for y, v in mc.items()]], ["₹50k Cr+", [[dts(y), v[1]] for y, v in mc.items()]], ["₹1L Cr+", [[dts(y), v[0]] for y, v in mc.items()]]], note="₹10k Cr+ club grew from 165 to 518 companies since 2015")
add(G, "in_top5", "India's 5 biggest companies", "Market value · ₹ lakh crore · 23 Dec 2026", "inrB", [["2026-12-23", 16571]], "Yahoo Finance (NSE prices)", kind="rank", note="Together worth ₹63.67 lakh crore")
S[-1]["rank"] = [["Reliance", 16571], ["HDFC Bank", 13190], ["Bharti Airtel", 12312], ["ICICI Bank", 11615], ["SBI", 9977]]
G = "Investors & flows"
sipm = [("2026-01",74.11,55.46),("2026-02",65.72,49.70),("2026-03",52.82,53.38),("2026-04",50.71,51.29),("2026-05",54.16,51.70),("2026-06",55.51,50.64),("2026-07",61.44,50.30),("2026-08",66.40,53.82),("2026-09",63.26,49.68),("2026-10",50.68,59.12),("2026-11",49.62,50.87)]
add(G, "sip_churn", "New SIPs vs stopped SIPs", "Registrations per month in 2026 · lakh", "num", [[me(m), n] for m, n, s in sipm], "AMFI", kind="bar",
    multi=[["New", [[me(m), n] for m, n, s in sipm]], ["Stopped or matured", [[me(m), s] for m, n, s in sipm]]], note="More SIPs stopped than started in Mar, Apr, Oct and Nov 2026 (stoppage ratio 102.5% in Nov)")
add(G, "sip_stop", "SIP stoppage ratio", "Stopped or matured SIPs ÷ new SIPs · %", "pct", [[me(m), round(s / n * 100, 1)] for m, n, s in sipm], "AMFI", kind="bar", note="Above 100% = more SIPs ended than started")
gold_etf = [["2023-12-31",27326],["2024-12-31",44595],["2025-02-28",55677],["2025-03-31",59000],["2025-09-30",90136],["2025-10-31",100000],["2025-12-31",127000],["2026-03-31",171000],["2026-08-31",191166],["2026-09-30",186310],["2026-10-31",179894]]
silver_etf = [["2025-10-31",40000],["2025-11-30",45000],["2026-05-31",95000],["2026-08-31",85488],["2026-09-30",81636],["2026-10-31",70221]]
add(G, "gold_etf", "Gold ETF assets", "Month-end AUM · ₹ crore", "inr", gold_etf, "AMFI", note="Gold ETF assets went from ₹27k Cr in Dec-23 to ₹1.8L Cr. Nov-26: ₹18,355 Cr went into gold and silver ETFs vs ₹6,929 Cr into equity funds")
add(G, "silver_etf", "Silver ETF assets", "Month-end AUM · ₹ crore", "inr", silver_etf, "AMFI", note="Silver ETF assets peaked near ₹95k Cr in May-26 and have since fallen to ₹70k Cr")

# ---- US markets
us = R("us.json")
G = "US markets"
add(G, "us_sp500", "S&P 500", "Month-end close", "num", from_list(*us["sp500"]), "Yahoo Finance (^GSPC)")
add(G, "us_nasdaq", "Nasdaq Composite", "Month-end close", "num", from_list(*us["nasdaq"]), "Yahoo Finance (^IXIC)")
add(G, "us_top5", "America's 5 biggest companies", "Market value · US$ trillion · 22 Dec 2026", "usdT", [["2026-12-22", us["top"][0][1]]], "Yahoo Finance", kind="rank", note=f"Together worth ${sum(v for _, v in us['top']) / 1000:.1f} trillion")
S[-1]["rank"] = us["top"]

heat = dict(sector_years=sec["yr"], nifty_months=sec["mr"])

sec = R("sectors.json")
import sys; sys.path.insert(0, os.path.dirname(__file__)); from info import INFO
for s in S: s["info"] = INFO.get(s["id"], "")
ORDER = ["Stocks", "Investors & flows", "Traders & tax", "IPOs", "Economy", "US markets"]
S.sort(key=lambda s: ORDER.index(s["group"]))
wk = R("nifty_weekly.json"); last = dt.date(2026, 12, 22)
nifty_weekly = [[(last - dt.timedelta(days=7 * (len(wk) - 1 - i))).isoformat(), x] for i, x in enumerate(wk)]
out = dict(generated="2026-12-22T14:30Z", series=S, sectors=sec, nifty_weekly=nifty_weekly, heat=heat)
json.dump(out, open("data/series.json", "w"), ensure_ascii=False, separators=(",", ":"))
print(len(S), "series;", sum(len(s["points"]) for s in S), "points")
for s in S: print(f'{s["id"]:20s} {len(s["points"]):4d}  last={s["points"][-1]}')
