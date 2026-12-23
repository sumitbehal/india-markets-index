// India Market Index — per-stock stats. Run in a tab on https://query1.finance.yahoo.com
// after src/list.js has stored the NSE constituent list in window.name (same tab).
// Returns one JSON string: breadth row, sector table, market-cap clubs, top companies, YTD leaders.
(async () => {
  const L = JSON.parse(window.name || 'null');
  if (!L || !L.rows) return 'ERROR: window.name has no constituent list. Run src/list.js on niftyindices.com in this tab first.';
  const rows = L.rows.map(r => { const [s, c, f] = r.split('|'); return {s, ind: L.cats[+c], n5: !!f}; });
  const DEF = ['HAL', 'BEL', 'BDL', 'MAZDOCK', 'COCHINSHIP', 'GRSE', 'BEML', 'DATAPATTNS', 'SOLARINDS', 'ZENTEC', 'MTARTECH'];
  const crumb = await fetch('/v1/test/getcrumb', {credentials: 'include'}).then(r => r.text());
  const mc = {};
  for (let i = 0; i < rows.length; i += 50) {
    const syms = rows.slice(i, i + 50).map(r => encodeURIComponent(r.s + '.NS')).join(',');
    try {
      const q = await fetch(`/v7/finance/quote?symbols=${syms}&crumb=${encodeURIComponent(crumb)}`, {credentials: 'include'}).then(r => r.json());
      for (const x of q.quoteResponse.result) if (x.marketCap) mc[x.symbol.replace(/\.NS$/, '')] = Math.round(x.marketCap / 1e7);
    } catch (e) {}
  }
  const n5 = rows.filter(r => r.n5), H = {};
  let k = 0;
  await Promise.all(Array.from({length: 8}, async () => {
    while (k < n5.length) {
      const r = n5[k++];
      for (let t = 0; t < 2 && !H[r.s]; t++) {
        try {
          const j = await fetch(`/v8/finance/chart/${encodeURIComponent(r.s + '.NS')}?range=2y&interval=1d`).then(x => x.json());
          const R = j.chart.result[0], c = R.indicators.quote[0].close;
          H[r.s] = R.timestamp.map((ts, i) => [new Date(ts * 1000 + 6 * 36e5).toISOString().slice(0, 10), c[i]]).filter(p => p[1] != null);
        } catch (e) {}
      }
    }
  }));
  const cnt = {}; Object.values(H).forEach(h => { const d = h.at(-1)[0]; cnt[d] = (cnt[d] || 0) + 1; });
  const asof = Object.keys(cnt).sort((a, b) => cnt[b] - cnt[a])[0];
  const yAgo = new Date(asof); yAgo.setDate(yAgo.getDate() - 365); const yA = yAgo.toISOString().slice(0, 10);
  const ys = String(+asof.slice(0, 4) - 1) + '-12-31', mon = asof.slice(0, 7);
  const med = a => { const b = [...a].sort((x, y) => x - y), m = b.length >> 1; return b.length ? (b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2) : null; };
  const st = {}; let n200 = 0, a200 = 0, n252 = 0, hi = 0, lo = 0;
  for (const r of n5) {
    const h = H[r.s]; if (!h || h.at(-1)[0] !== asof) continue;
    const c = h.map(p => p[1]), last = c.at(-1), o = {};
    const bi = h.findLastIndex(p => p[0] <= yA); if (bi >= 0 && h[0][0] <= yA) o.r1 = (last / c[bi] - 1) * 100;
    const yi = h.findLastIndex(p => p[0] <= ys); if (yi >= 0) o.ytd = (last / c[yi] - 1) * 100;
    if (c.length >= 200) { n200++; if (last > c.slice(-200).reduce((a, b) => a + b, 0) / 200) a200++; }
    if (c.length >= 253) {
      n252++; let H1 = false, L1 = false;
      h.forEach((p, i) => { if (i >= 252 && p[0].startsWith(mon)) { const w = c.slice(i - 252, i); if (p[1] > Math.max(...w)) H1 = true; if (p[1] < Math.min(...w)) L1 = true; } });
      hi += H1; lo += L1;
    }
    st[r.s] = o;
  }
  const by = {}; for (const r of n5) if (st[r.s] && st[r.s].r1 != null) (by[r.ind] = by[r.ind] || []).push(st[r.s].r1);
  by['Defence*'] = DEF.filter(s => st[s] && st[s].r1 != null).map(s => st[s].r1);
  const r1 = Object.values(st).filter(o => o.r1 != null).map(o => o.r1);
  const sec = Object.entries(by).filter(([, v]) => v.length >= 10).map(([n, v]) => [n, +med(v).toFixed(1), v.length, Math.round(v.filter(x => x > 0).length / v.length * 100)]).sort((a, b) => b[1] - a[1]);
  const E = [-Infinity, -40, -20, 0, 20, 50, 100, Infinity], buckets = E.slice(0, -1).map((e, i) => r1.filter(x => x >= e && x < E[i + 1]).length);
  const caps = Object.values(mc);
  const top = Object.entries(mc).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const ytd = Object.entries(st).filter(([, o]) => o.ytd != null).sort((a, b) => b[1].ytd - a[1].ytd).map(([s, o]) => [s, +o.ytd.toFixed(1)]);
  const defYtd = med(DEF.filter(s => st[s] && st[s].ytd != null).map(s => st[s].ytd));
  return JSON.stringify({
    asof, histories: Object.keys(H).length, quotes: caps.length,
    breadth: [+(a200 / n200 * 100).toFixed(1), n200, hi, lo, n252],
    sectors: {sec, n: r1.length, median: +med(r1).toFixed(1), up: r1.filter(x => x > 0).length, buckets, asof},
    mcap: {c1l: caps.filter(v => v >= 1e5).length, c50k: caps.filter(v => v >= 5e4).length, c10k: caps.filter(v => v >= 1e4).length, total: caps.reduce((a, b) => a + b, 0)},
    top, defence_ytd: defYtd == null ? null : +defYtd.toFixed(1), ytd_best: ytd.slice(0, 10), ytd_worst: ytd.slice(-10).reverse()
  });
})()
