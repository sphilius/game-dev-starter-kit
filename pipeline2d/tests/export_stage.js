// Writes stage_from_app.json and ferry.shots.json from app/index.html's own code, for test_shotlist.py.
// Run after changing the stage maths in the app: node tests/export_stage.js   (needs playwright)
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
(async () => {
  const b = await chromium.launch(), p = await b.newPage();
  await p.goto('file://' + path.join(__dirname, '../shotlist/app/index.html'), { waitUntil: 'domcontentloaded' });
  const round = (k, v) => typeof v === 'number' ? +v.toFixed(6) : v;
  const out = await p.evaluate(() => {
    const S = PanelStudio, o = { parts: {}, items: {}, stages: [] };
    for (const kind in S.K.items) o.items[kind] = S.itemParts({ kind, x: 1, y: .4, z: -2, turn: 30, tilt: 10, scale: 1.2 });
    for (const k in S.POSES) o.parts[k] = S.figureParts({ x: .5, z: -.3, turn: 35, y: .2, scale: 1.1, pose: k });
    for (const size of ['wide', 'full', 'medium', 'close', 'extreme', 'shoulder']) for (const angle of ['eye', 'low', 'high', 'top', 'dutch'])
      for (const who of [[], ['a'], ['a', 'b'], ['a', 'b', 'c']]) for (const action of size === 'full' ? ['He runs away', 'He walks away'] : ['He runs away']) {
        const q = { size, angle, who, action, lines: size === 'full' ? [{ text: 'x' }] : [] }, st = S.defaultStage(q, 1.3);
        o.stages.push([q, st, S.camera(st.cam)]);
      }
    return o;
  });
  fs.writeFileSync(path.join(__dirname, 'stage_from_app.json'), JSON.stringify(out, round) + '\n');
  await p.waitForSelector('[data-a=example]'); await p.click('[data-a=example]');
  const book = await p.evaluate(() => PanelStudio.shots());
  book.shots.forEach((s, i) => s.id = 's' + (i + 1));
  fs.writeFileSync(path.join(__dirname, 'ferry.shots.json'), JSON.stringify(book, round, 1) + '\n');
  await b.close();
})();
