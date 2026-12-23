// India Market Index — Yahoo pulls. Run in a tab on https://query1.finance.yahoo.com
// Returns the last close of each of the past 6 months (Sensex, S&P 500, Nasdaq, USD/INR, COMEX gold, Brent)
// and market caps of the largest US companies (US$ billion).
(async () => {
  const S = {sensex: '^BSESN', sp500: '^GSPC', nasdaq: '^IXIC', usdinr: 'INR=X', gold_usd: 'GC=F', brent: 'BZ=F'}, out = {daily: {}};
  for (const [k, sym] of Object.entries(S)) {
    try {
      const j = await fetch(`/v8/finance/chart/${encodeURIComponent(sym)}?range=6mo&interval=1d`).then(r => r.json());
      const R = j.chart.result[0], c = R.indicators.quote[0].close;
      const m = {}; R.timestamp.forEach((t, i) => { if (c[i] != null) { const d = new Date(t * 1000 + 6 * 36e5).toISOString().slice(0, 10); m[d.slice(0, 7)] = [d, +c[i].toFixed(2)]; } });
      out.daily[k] = Object.values(m);  // last close of each month
    } catch (e) { out.daily[k] = 'ERROR ' + e; }
  }
  try {
    const crumb = await fetch('/v1/test/getcrumb', {credentials: 'include'}).then(r => r.text());
    const syms = 'AAPL,MSFT,NVDA,GOOGL,AMZN,META,AVGO,TSLA,BRK-B,LLY,WMT,JPM,V,ORCL';
    const q = await fetch(`/v7/finance/quote?symbols=${syms}&crumb=${encodeURIComponent(crumb)}`, {credentials: 'include'}).then(r => r.json());
    out.us_caps = q.quoteResponse.result.map(x => [x.symbol, Math.round(x.marketCap / 1e9)]).sort((a, b) => b[1] - a[1]);
  } catch (e) { out.us_caps = 'ERROR ' + e; }
  return JSON.stringify(out);
})()
