# India Market Index

How India is investing: about 60 charts on Indian markets, from Nifty and breadth to FII vs DII flows, SIPs, F&O losses, IPOs and the economy. Every chart can be shared on X as an image.

Live page: https://sumitbehal.github.io/india-markets-index/

## How it updates

- **Every Saturday 08:31 IST** a GitHub Action (`.github/workflows/weekly.yml`) runs `scripts/fetch_github.py` (Nifty and sector indices, VIX, P/E, drawdown, volatility, returns and the heatmaps, all from niftyindices.com), then `scripts/weekly.py` merges everything into `data/series.json`, rebuilds `index.html` and deploys to GitHub Pages. If a source fails, last week's values stay and the run summary says what was skipped.
- **Monthly Claude run** (`claude/RUNBOOK.md`): adds official figures (AMFI SIPs and ETFs, NSDL FPI flows, demat accounts, UPI, CPI, repo rate, SEBI and tax data) and the charts that need Yahoo Finance in a real browser (Sensex, US indices, rupee, gold, oil, 500-stock breadth and sectors, market-cap clubs, India and US top 5), then pushes. Any push rebuilds and redeploys the page.
- Run it by hand: Actions → "Update and deploy" → Run workflow.

## Files

| Path | What it is |
|---|---|
| `template.html` | The page. `weekly.py` pastes the data JSON in place of `/*DATA*/` to make `index.html`. |
| `data/series.json` | Every chart's data. Source of truth; only ever appended to. |
| `data/manual.json` | Pending hand-collected figures (format in `scripts/weekly.py`). |
| `scripts/fetch_github.py` | Pulls the week's market data into `run/`. |
| `scripts/weekly.py` | Merges `run/` and `data/manual.json`, recomputes derived charts and notes, rebuilds the page. |
| `claude/RUNBOOK.md` | Steps for the monthly Claude run. |
| `scripts/build_seed.py`, `scripts/info.py` | One-off builder of the original history (Dec 2026). Not used weekly. |
| `claude/*.js` | Browser pulls used by the monthly Claude run. |

Data: NSE, niftyindices.com, BSE, Yahoo Finance, AMFI, NSDL, CDSL, NPCI, RBI, MoSPI, SEBI, CBDT, FRED. Nothing here is investment advice.
