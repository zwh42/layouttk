// End-to-end check of locally generated HTML. With a current wheel, the CLI
// and Playwright installed: node scripts/check_viewer.cjs target/release/layouttk
// Set BROWSER=webkit or BROWSER=firefox to exercise another installed engine.
'use strict';

const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const playwright = require('playwright');

const env = process.env;
const source = path.resolve(__dirname, '../tests/fixtures/public_layouts/openebl-mzi.oas');
const cell = 'EBeam_LukasChrostowski_MZI';
const engine = env.BROWSER || 'chromium';
const cli = process.argv[2] || 'layouttk';
const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'layouttk-review-'));
const local = file => path.join(directory, file);
const url = file => pathToFileURL(local(file)).href;

function render() {
  execFileSync(cli, ['view', 'html', source, local('cli.html'), '--cell', cell]);
  execFileSync(env.PYTHON || 'python', ['-c', `
from layouttk import Layout, write_viewer
from pathlib import Path
import sys
d = Path(sys.argv[1])
write_viewer(Layout.read(sys.argv[2]), d / "python.html", cell=sys.argv[3], label_size=4200)
l = Layout()
l.add_cell('untrusted</script>&"')
l.add_circle(l.top_cells[0], (5, 0), (-100, -90), 80)
write_viewer(l, d / "escaped.html")
l = Layout()
o = 2**54 + 45
l.add_cell("FAR")
l.add_cell("LOCAL")
l.add_polygon("FAR", (1, 0), [(o,-o), (o+1200,-o), (o+1200,900-o), (o,900-o)])
l.add_reference("LOCAL", "FAR", (-o,o))
l.write(d / "far.oas")
write_viewer(l, d / "python-far.html", cell="LOCAL")
`, directory, source, cell]);
  execFileSync(cli, ['view', 'html', local('far.oas'), local('cli-far.html'), '--cell', 'FAR']);
}

async function drag(page, start, end) {
  await page.mouse.move(...start);
  await page.mouse.down();
  await page.mouse.move(...end, {steps: 3});
  await page.mouse.up();
}

async function check(page, kind) {
  await page.goto(url(kind + '.html'));
  const at = selector => page.locator(selector);
  assert.equal(await at('html').getAttribute('lang'), 'zh-CN');
  assert.equal(await at('#cell-title').textContent(), cell);
  assert.equal(await at('#layer-count').textContent(), '8/8');
  await at('#find').fill('1/0，1/10 1/99');
  await at('#find').press('Enter');
  assert.equal(await at('#layer-count').textContent(), '3/8');
  await page.keyboard.press('m');
  await page.mouse.click(510, 350);
  await page.mouse.click(701, 370);
  assert.match(await at('#status').textContent(), /DBU.*µm/);
  const view = () => at('#drawing').getAttribute('viewBox');
  const initial = await view();
  await page.keyboard.press('Escape');
  await page.keyboard.down('Shift');
  await drag(page, [370, 145], [1010, 570]);
  await page.keyboard.up('Shift');
  assert.notEqual(await view(), initial);
  await page.keyboard.press('f');
  assert.deepEqual((await view()).split(' ').map(Number), initial.split(' ').map(Number));
  await page.keyboard.press('r');
  assert.ok(await at('#agent').isDisabled());

  // The public MZI spans (0,0) to (605000,410000) DBU in both files.
  // Derive expectations from the fit and CSS viewport, independently of
  // SVG transforms, including the Y inversion and the CLI origin.
  const box = await at('#drawing').boundingBox();
  const scale = Math.min(box.width/665500, box.height/470500);
  const x = n => box.x + box.width/2 + (n-302500)*scale;
  const y = n => box.y + box.height/2 - (n-205000)*scale;
  const a = [Math.round(x(53000)), Math.round(y(121000))];
  const b = [Math.round(x(108000)), Math.round(y(151000))];
  const expected = [
    [Math.floor((a[0]-x(0))/scale), Math.floor((y(0)-a[1])/scale)],
    [Math.ceil((b[0]-x(0))/scale), Math.ceil((y(0)-b[1])/scale)]
  ];
  for (const [start,end] of [[a,b],[b,a]]) {
    await drag(page,start,end);
    assert.equal(await at('#window').inputValue(), expected.flat().join(','));
    assert.deepEqual(await at('#drawing').boundingBox(), box);
  }
  await at('#window').click();
  assert.equal(await at('#window').evaluate(input =>
    input.value.slice(input.selectionStart,input.selectionEnd)), expected.flat().join(','));
  await at('#language').selectOption('en');
  assert.equal(await at('html').getAttribute('lang'), 'en');
  assert.equal(await at('#window').inputValue(), expected.flat().join(','));
  assert.equal(await at('#layer-count').textContent(), '3/8');
  if (kind === 'python') {
    await at('#depth').selectOption('0');
    assert.ok(await at('#agent').isDisabled());
    await at('#depth').selectOption('');
  }
  await at('#hide').click();
  assert.ok(await at('#agent').isDisabled());
  await at('#show').click();
  await at('#labels').uncheck();
  await at('#agent').click();
  const fallback = at('#fallback');
  await fallback.waitFor({state:'visible'});
  const text = await fallback.inputValue();
  assert.equal(await fallback.evaluate(input =>
    input.value.slice(input.selectionStart,input.selectionEnd)), text);
  const args = {cell, svg_window:expected, layers:[[1,0],[1,10],[1,99]], labels:false};
  assert.deepEqual(JSON.parse(text),args);
  // Use the copied arguments to generate a real clip with the native CLI.
  const output = local(kind + '.svg');
  execFileSync(cli, ['view', 'svg', source, output, '--cell', cell,
    '--window=' + args.svg_window.flat().join(','), '--no-labels',
    ...args.layers.flatMap(pair => ['--layer',pair.join('/')])]);
  assert.match(fs.readFileSync(output, 'utf8'), /<path /);
  await at('#copy').click();
  assert.equal(await fallback.inputValue(), expected.flat().join(','));
  await page.keyboard.press('Escape');
  assert.ok(await at('#bounds').isHidden());
  await page.setViewportSize({width: 320, height: 560});
  await at('#sidebar').waitFor({state:'hidden'});
  await at('#panel').click();
  assert.ok(await at('#sidebar').isVisible());
  assert.equal(await page.evaluate(() => document.body.scrollWidth), 320);
  console.log(kind, text);
  return text;
}

// Verify the copied text directly. JSON.parse alone would round 64-bit values.
async function checkFarOrigin(page, kind) {
  const at = selector => page.locator(selector);
  await page.setViewportSize({width:1200,height:750});
  await page.goto(url(kind + '-far.html'));
  const o = 2n**54n + 45n;
  for (const offset of kind === 'cli' ? [o] : [0n,o,0n]) {
    const name = offset === 0n ? 'LOCAL' : 'FAR';
    if (kind === 'python') await at('#cell').selectOption({label:name});
    await at('#region').click();
    const box = await at('#drawing').boundingBox();
    const s = Math.min(box.width/1320,box.height/1020);
    const x = box.x + box.width/2, y = box.y + box.height/2;
    const a = [Math.floor(x)-127, Math.floor(y)+84];
    const b = [Math.ceil(x)+166, Math.ceil(y)-92];
    const expected = [offset+BigInt(Math.floor(600+(a[0]-x)/s)),
                      BigInt(Math.floor(450+(y-a[1])/s))-offset,
                      offset+BigInt(Math.ceil(600+(b[0]-x)/s)),
                      BigInt(Math.ceil(450+(y-b[1])/s))-offset];
    await drag(page,b,a);
    assert.equal(await at('#window').inputValue(),expected.join(','));
    await at('#agent').click();
    const args = await at('#fallback').inputValue();
    assert.equal(JSON.parse(args).cell,name);
    assert.ok(args.includes('"svg_window":[['+expected.slice(0,2)+'],['+expected.slice(2)+']]'));
  }
}

async function run() {
  render();
  const browser = await playwright[engine].launch({executablePath:env.BROWSER_EXECUTABLE});
  const problems = [];
  try {
    for (const kind of ['cli','python']) {
      const page = await browser.newPage({locale:'zh-CN', viewport:{width:1200,height:750}});
      page.setDefaultTimeout(5000);
      page.on('pageerror', error => problems.push(error.message));
      page.on('request', req => { if (!req.url().startsWith('file:')) problems.push(req.url()); });
      // Exercise the local-file fallback, without accessing the OS clipboard.
      await page.addInitScript(() => Object.defineProperty(navigator, 'clipboard', {value:undefined}));
      await check(page,kind);
      await checkFarOrigin(page,kind);
      await page.goto(url('escaped.html'));
      assert.equal(await page.locator('#cell-title').textContent(), 'untrusted</script>&"');
      assert.equal(await page.locator('script').count(), 1);
      await page.close();
    }
    assert.deepEqual(problems,[]);
    console.log(engine,browser.version(),'OK');
  } finally {
    await browser.close();
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; })
  .finally(() => fs.rmSync(directory,{force:true,recursive:true}));
