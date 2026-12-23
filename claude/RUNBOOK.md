# India Market Index — monthly Claude run

Live page: https://sumitbehal.github.io/india-markets-index/ · Repo: sumitbehal/india-markets-index

GitHub Actions already refreshes the NSE indices, VIX, P/E, sector heatmap, Nifty drawdown, volatility and returns every Saturday (`scripts/fetch_github.py`). This monthly run adds what GitHub cannot get:
- charts that need Yahoo Finance in a real browser (Yahoo does not allow automated requests from cloud servers): Sensex, S&P 500, Nasdaq, rupee, gold, Brent, 500-stock breadth and sector table, market-cap clubs, India and US top 5;
- official monthly and yearly figures (AMFI, NSDL, NPCI, MoSPI, RBI, SEBI, CBDT).

Never hand-edit `index.html` or delete history in `data/series.json`.

## 1. Repo

Attach `sumitbehal/india-markets-index` with push access (add_repo), clone it, `mkdir -p run`.

## 2. Browser pulls (built-in browser on Sumit's Mac; else Claude in Chrome)

Load the `built-in-browser` skill first. Run each script by passing `await ` + the file's text to `javascript_tool`; write the returned JSON string unchanged to the file named.
1. Open a tab at `https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range=1d`, run `claude/yahoo.js` → `run/yahoo.json`.
2. Navigate the same tab to `https://www.niftyindices.com/`, run `claude/list.js` (should say ~750 stocks, 500 in Nifty 500). Navigate the same tab back to the Yahoo URL above and run `claude/stocks.js` (1–3 minutes) → `run/stocks.json`. Check `histories` ≥ 450 and `quotes` ≥ 700, else run it once more.

If no browser with JavaScript is reachable, skip this section and say so in the report.

## 3. Official monthly and yearly figures → `data/manual.json`

Check each source below for figures newer than the last point in `data/series.json` (look at each series' last date first). Use the official source; a reputable report quoting the official source is acceptable only if the official page cannot be read, and then say so in the summary. Never estimate a figure. Skip anything not yet published.

Format (all keys optional):
```json
{"points": {"sip": [["2026-12-31", 31500]]},
 "multi": {"sip_churn": {"New": [["2026-12-31", 52.1]], "Stopped or matured": [["2026-12-31", 48.3]]}},
 "notes": {"gold_etf": "one short sentence with the latest fact"}}
```
Dates: monthly figures use the month-end date (or today's date for a month in progress). Financial-year totals use `YYYY-03-31`; a running FY-to-date total uses today's date (it shows as "FY27 YTD" and is replaced by the full year when `YYYY-03-31` is added). Calendar-year counts use today's date during the year.

| Series id | Unit | Source | When |
|---|---|---|---|
| `sip` | ₹ crore per month | AMFI monthly data | ~10th of each month |
| `mf_aum` | ₹ lakh crore | AMFI | monthly |
| `sip_churn` (multi `New`, `Stopped or matured`) | lakh registrations | AMFI | monthly |
| `gold_etf`, `silver_etf` | ₹ crore AUM | AMFI | monthly |
| `demat` | crore accounts (NSDL + CDSL) | NSDL, CDSL, SEBI bulletin | monthly |
| `active` | crore active NSE clients | NSE market pulse | monthly |
| `fpi_2026` | ₹ crore net equity, per month (current month to date) | NSDL FPI (fpi.nsdl.co.in) | weekly |
| `fpi_fy` | ₹ crore net equity, FY to date | NSDL FPI | weekly |
| `dii_fy` | ₹ crore net, per FY | NSE/BSE DII data | after each FY |
| `upi_vol` | billion transactions per month | NPCI | ~1st of month |
| `upi_val` | ₹ lakh crore per month | NPCI | ~1st of month |
| `cpi` | % year on year | MoSPI | ~12th |
| `repo` | % | RBI MPC | when changed (step chart: add a point dated the decision month) |
| `gsec10` | % monthly average | FRED `INDIRLTLT01STM` (cloud browser: `https://fred.stlouisfed.org/graph/fredgraph.csv?id=INDIRLTLT01STM`) | monthly |
| `stt`, `dtax` (₹ lakh crore), `gst` (₹ lakh crore) | per FY | CBDT / Finance Ministry / PIB | after each FY; update notes with FY-to-date |
| `fo_loss_share`, `fo_losses`, `fo_stt` | per FY | SEBI F&O study | when SEBI publishes (usually Jul–Sep). For `fo_stt` also set `rank` [["Options", x], ["Futures", y]] |
| `ipo_count` | mainboard IPOs listed this calendar year | NSE / BSE IPO lists | monthly |

Also update a series' note when it quotes a figure that has changed (e.g. `fpi_fy` "Last bar: FY27 to 22 Dec", `cpi`, `gst`, `stt`, `repo`, `gold_etf`, `silver_etf`). Keep notes to one plain sentence.

## 4. Build and push

1. `python3 scripts/weekly.py` — merges `run/` and `data/manual.json` (then empties it), rebuilds `index.html`, prints every series whose latest value changed. Read it: an index moving more than ~15% in a week, or a value of the wrong scale, means a bad pull; fix or drop that input and rerun.
2. `git add index.html data/series.json data/manual.json && git commit -m "Monthly update: <as-of date>" && git push`. The push triggers the "Update and deploy" workflow, which republishes the page. Check that run finishes green (`gh api repos/sumitbehal/india-markets-index/actions/runs`).

## 5. Report

One short message to Sumit (under 120 words): what was added (new monthly figures with their values), the latest breadth and top-5 changes, and anything skipped or broken.
