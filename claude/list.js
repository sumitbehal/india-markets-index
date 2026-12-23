// India Market Index — step 1 of the stock stats. Run in a tab on https://www.niftyindices.com/
// Stores the Nifty Total Market list (with industry, and a flag for Nifty 500 members) in window.name,
// which survives the tab's next navigation to query1.finance.yahoo.com, where src/stocks.js reads it.
(async () => {
  const p = async f => (await fetch('/IndexConstituent/' + f).then(r => r.text())).trim().split(/\r?\n/).slice(1).map(l => l.split(','));
  const a = await p('ind_nifty500list.csv'), t = await p('ind_niftytotalmarket_list.csv'), s5 = new Set(a.map(r => r[2])), ind = {};
  for (const r of [...t, ...a]) ind[r[2]] = r[1];
  const cats = [...new Set(Object.values(ind))];
  const rows = [...new Set([...t.map(r => r[2]), ...a.map(r => r[2])])].map(s => s + '|' + cats.indexOf(ind[s]) + (s5.has(s) ? '|1' : ''));
  window.name = JSON.stringify({cats, rows});
  return `stored ${rows.length} stocks (${a.length} in Nifty 500)`;
})()
