const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
/* Headless browser smoke test of buckling-dsm (Playwright).
 * Usage:  python -m http.server 8765   (in the repository root, another terminal)
 *         node tools/gui_smoke_test.js
 * Offline: set PYODIDE_DIR (an extracted Pyodide 0.27.7 full release) and PLOTLY_JS
 * (plotly.min.js 2.35.2) to serve the CDN files locally. OUT sets the output folder. */
const PYO = process.env.PYODIDE_DIR;
const PLOTLY = process.env.PLOTLY_JS;
const OUT = process.env.OUT || '.';
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1500, height: 1100 }, acceptDownloads: true });
  const logs = [];
  page.on('console', m => { if (m.type() === 'error') logs.push(m.text()); });
  page.on('pageerror', e => logs.push('pageerror: ' + e.message));
  if (PYO && PLOTLY) await page.context().route('https://cdn.jsdelivr.net/**', async (route) => {
    const u = route.request().url();
    if (u.includes('plotly')) return route.fulfill({ path: PLOTLY, contentType: 'application/javascript' });
    const m = u.match(/pyodide\/v[^/]+\/full\/(.*)$/);
    if (m) { const f = path.join(PYO, m[1]); if (fs.existsSync(f)) return route.fulfill({ path: f, contentType: f.endsWith('.js')||f.endsWith('.mjs') ? 'application/javascript' : f.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream', headers: {'Access-Control-Allow-Origin':'*'} }); }
    return route.abort();
  });
  await page.goto('http://localhost:8765/buckling-dsm/index.html');
  await page.waitForFunction(() => window.cfsdsmReady === true, null, { timeout: 180000 });
  // sigma section, bending only
  await page.selectOption('#family', 'sigma');
  await page.click('#inTabs button[data-pane="mat"]');
  await page.uncheck('#actP');
  await page.click('#inTabs button[data-pane="sec"]');
  await page.waitForTimeout(1500);
  await page.locator('#secSvgWrap').screenshot({ path: OUT + '/sigma_section.png' });
  await page.click('#run');
  await page.waitForFunction(() => /Done in/.test(document.getElementById('progMsg').textContent) || document.querySelector('#progMsg .errbox'), null, { timeout: 300000 });
  console.log('run:', await page.textContent('#progMsg'));
  const info = await page.evaluate(() => { const ar = state.result.actions.Mxx; return { crit: ar.critical, dsm: { Rn: ar.dsm.Rn, gov: ar.dsm.governing_mode } }; });
  console.log(JSON.stringify({ L: info.crit.L && [info.crit.L.length, info.crit.L.load_factor], D: info.crit.D && [info.crit.D.length, info.crit.D.load_factor], w: info.crit.warnings, dsm: info.dsm }));
  // distortional mode 2D
  await page.evaluate(() => { const ar = state.result.actions.Mxx; selectMode(nearestIndex(ar.signature.lengths, ar.critical.D.length)); });
  await page.waitForTimeout(500);
  await page.locator('#modePlot').screenshot({ path: OUT + '/sigma_D_2d.png' });
  // global 3D
  await page.evaluate(() => { const ar = state.result.actions.Mxx; selectMode(nearestIndex(ar.signature.lengths, 3000)); });
  await page.click('#viewSeg button[data-v="3d"]');
  await page.waitForTimeout(1500);
  await page.locator('#modePlot').screenshot({ path: OUT + '/sigma_G_3d.png' });
  await page.evaluate(() => { const ar = state.result.actions.Mxx; selectMode(nearestIndex(ar.signature.lengths, ar.critical.L.length)); });
  await page.fill('#nhw', '4'); await page.dispatchEvent('#nhw', 'input');
  await page.waitForTimeout(1200);
  await page.locator('#modePlot').screenshot({ path: OUT + '/sigma_L_3d.png' });
  // animation start/stop
  await page.click('#anim'); await page.waitForTimeout(700); await page.click('#anim');
  // report download
  await page.click('#mainTabs button[data-tab="report"]');
  const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#xReport')]);
  await dl.saveAs(OUT + '/report.html');
  const [dl2] = await Promise.all([page.waitForEvent('download'), page.click('#xCurves')]);
  await dl2.saveAs(OUT + '/curves.csv');
  const [dl3] = await Promise.all([page.waitForEvent('download'), page.click('#xSpec')]);
  await dl3.saveAs(OUT + '/spec.json');
  // custom section import from CSV
  await page.click('#mainTabs button[data-tab="design"]');
  const csv = '# test\nkind,a,b,c\nnode,0,60,150\nnode,1,0,150\nnode,2,0,0\nnode,3,60,0\nelement,0,1,1.5\nelement,1,2,1.5\nelement,2,3,1.5\n';
  fs.writeFileSync(OUT + '/plainc.csv', csv);
  await page.setInputFiles('#importFile', OUT + '/plainc.csv');
  await page.waitForTimeout(2000);
  console.log('custom family:', await page.inputValue('#family'), await page.textContent('#secInfo'));
  await page.locator('#tab-design').screenshot({ path: OUT + '/custom.png' });
  console.log('errors:', logs.join('\n') || 'none');
  if (logs.length) process.exitCode = 1;
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
