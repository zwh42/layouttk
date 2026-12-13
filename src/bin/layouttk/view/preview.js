'use strict';
const byId = id => document.getElementById(id);
const stage = byId('stage'), svg = stage.querySelector('svg');
const sidebar = byId('sidebar'), theme = byId('theme');
const narrow = matchMedia('(max-width:740px)'), dark = matchMedia('(prefers-color-scheme:dark)');
function appearance() {
  document.documentElement.dataset.theme = theme.value === 'system'
    ? (dark.matches ? 'dark' : 'light') : theme.value;
}
function showPanel(show) {
  sidebar.hidden = !show;
  byId('panel').setAttribute('aria-expanded', show);
}
theme.onchange = dark.onchange = appearance;
byId('panel').onclick = () => {
  showPanel(sidebar.hidden);
  if (narrow.matches && !sidebar.hidden) byId('close').focus();
};
byId('close').onclick = () => { showPanel(false); byId('panel').focus(); };
narrow.onchange = () => showPanel(!narrow.matches);
appearance();
showPanel(!narrow.matches);

const layers = Array.from(byId('layers').querySelectorAll('input'));
const groups = svg.querySelectorAll('g[data-layer]');
const labels = svg.querySelectorAll('text');
const objects = byId('objects'), total = Number(objects.textContent);
objects.textContent = total.toLocaleString() + (total === 1 ? ' object' : ' objects');
function updateLayers() {
  let visible = 0;
  layers.forEach((input, i) => {
    groups[i].style.display = input.checked ? '' : 'none';
    if (input.checked) visible++;
  });
  // Keep lower layers readable when many masks overlap.
  svg.style.setProperty('--fill', Math.max(.08, Math.min(.3, 1.1 / Math.max(visible, 1))));
  byId('count').textContent = visible + ' / ' + layers.length;
  byId('empty').hidden = visible > 0;
  if (!layers.length) byId('empty').textContent = 'No geometry in this selection';
}
byId('layers').onchange = updateLayers;
byId('all').onclick = byId('none').onclick = event => {
  for (const input of layers) input.checked = event.currentTarget.id === 'all';
  updateLayers();
};
function toggle(id, className, enabled) {
  byId(id).setAttribute('aria-pressed', enabled);
  stage.classList.toggle(className, enabled);
}
byId('grid').onclick = () => toggle('grid', 'grid', !stage.classList.contains('grid'));
function showLabels(show) {
  byId('labels').setAttribute('aria-pressed', show);
  stage.classList.toggle('no-labels', !show);
  byId('show-labels').hidden = show || !labels.length;
}
byId('labels').hidden = !labels.length;
byId('labels').onclick = () => showLabels(stage.classList.contains('no-labels'));
byId('show-labels').onclick = () => showLabels(true);
byId('show-labels').textContent = 'Show ' + labels.length + (labels.length === 1 ? ' label' : ' labels');
// Dense annotation layers can completely cover the fitted geometry.
showLabels(labels.length <= 20 || labels.length === total);
updateLayers();
toggle('grid', 'grid', true);

// The exported SVG uses a local origin at the upper left. Keep the absolute
// i64 coordinates separate so small offsets survive even near the i64 limits.
const x0 = BigInt(document.body.dataset.x), y0 = BigInt(document.body.dataset.y);
const dbu = Number(document.body.dataset.dbu);
const base = svg.getAttribute('viewBox').split(' ').map(Number);
let box = base.slice(), drag = null, line = null, drawing = false;
const ruler = byId('ruler'), distance = byId('distance'), cursor = byId('cursor');
function lengthText(nm) {
  const unit = nm >= 1e6 ? 1e6 : (nm >= 1000 ? 1000 : 1);
  return Number((nm / unit).toPrecision(6)) + (unit === 1 ? ' nm' : unit === 1000 ? ' µm' : ' mm');
}
byId('dbu').textContent = lengthText(dbu) + ' / DBU';
function point(event) {
  return new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
}
function drawLine() {
  ruler.hidden = !line;
  if (!line) {
    distance.textContent = stage.classList.contains('measuring') ? 'Choose two points to measure' : '';
    return;
  }
  const [a, b] = line, rect = stage.getBoundingClientRect(), matrix = svg.getScreenCTM();
  const start = a.matrixTransform(matrix), dx = b.x - a.x, dy = b.y - a.y;
  ruler.style.left = (start.x - rect.left) + 'px';
  ruler.style.top = (start.y - rect.top - 1) + 'px';
  ruler.style.width = (Math.hypot(dx, dy) * matrix.a) + 'px';
  ruler.style.transform = 'rotate(' + Math.atan2(dy, dx) + 'rad)';
  distance.textContent = '≈ ' + lengthText(Math.hypot(dx, dy) * dbu);
}
function redraw() {
  svg.setAttribute('viewBox', box.join(' '));
  const matrix = svg.getScreenCTM(), rect = stage.getBoundingClientRect(), scale = matrix.a;
  if (!scale || !rect.height) return;
  // Choose an integer DBU grid anchored at the layout origin. The scale bar
  // can describe a fraction of a grid interval at very high magnification.
  const target = 100 / scale, power = 10 ** Math.floor(Math.log10(target));
  const step = (target >= 5 * power ? 5 : target >= 2 * power ? 2 : 1) * power;
  const grid = Math.max(1, Math.round(step));
  const left = matrix.e - rect.left - Number(x0 % BigInt(grid)) * scale;
  const top = matrix.f - rect.top + Number(y0 % BigInt(grid)) * scale;
  stage.style.setProperty('--step', grid * scale + 'px');
  stage.style.backgroundPosition = left + 'px ' + top + 'px';
  svg.style.setProperty('--label-size', 12 / scale + 'px');
  byId('scale').style.width = step * scale + 'px';
  byId('scale').textContent = lengthText(step * dbu);
  drawLine();
}
function zoom(factor, anchor) {
  const [x, y, w, h] = box;
  const center = anchor || {x:x + w / 2, y:y + h / 2};
  const ratio = Math.max(base[2] / 100000, Math.min(base[2] * 4, w * factor)) / w;
  box = [center.x + (x - center.x) * ratio, center.y + (y - center.y) * ratio, w * ratio, h * ratio];
  redraw();
}
byId('fit').onclick = () => { box = base.slice(); redraw(); };
byId('in').onclick = () => zoom(1 / 1.5);
byId('out').onclick = () => zoom(1.5);
stage.addEventListener('wheel', event => {
  event.preventDefault();
  zoom(Math.exp(Math.sign(event.deltaY) * .18), point(event));
}, {passive:false});
function setTool(measure) {
  toggle('measure', 'measuring', measure);
  byId('pan').setAttribute('aria-pressed', !measure);
  drag = line = null;
  drawing = false;
  drawLine();
}
byId('pan').onclick = () => setTool(false);
byId('measure').onclick = () => setTool(true);
stage.onpointerdown = event => {
  if (!event.isPrimary || event.button !== 0) return;
  if (narrow.matches) showPanel(false);
  stage.setPointerCapture(event.pointerId);
  const p = point(event);
  if (drawing) {
    line[1] = p;
    drawing = false;
    drawLine();
    return;
  }
  drag = {x:event.clientX, y:event.clientY, box, scale:svg.getScreenCTM().a};
  if (stage.classList.contains('measuring')) {
    line = [p, p];
    drawing = true;
    drawLine();
  }
};
stage.onpointermove = event => {
  if (!event.isPrimary) return;
  if (drag && !drawing) {
    const [x, y, w, h] = drag.box;
    box = [x + (drag.x - event.clientX) / drag.scale, y + (drag.y - event.clientY) / drag.scale, w, h];
    redraw();
  }
  const p = point(event);
  cursor.textContent = 'X ' + (x0 + BigInt(Math.round(p.x))) + '   Y ' + (y0 - BigInt(Math.round(p.y))) + ' DBU';
  if (drawing) { line[1] = p; drawLine(); }
};
stage.onpointerup = event => {
  if (!event.isPrimary) return;
  if (drawing && drag && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 3) {
    line[1] = point(event);
    drawing = false;
    drawLine();
  }
  drag = null;
};
stage.onpointercancel = () => setTool(false);
stage.onpointerleave = () => { cursor.textContent = ''; };
const shortcuts = new Map([['p','pan'],['m','measure'],['Escape','pan'],['+','in'],['=','in'],['-','out'],
                           ['f','fit'],['Home','fit'],['g','grid'],['l','labels']]);
document.addEventListener('keydown', event => {
  if (event.metaKey || event.ctrlKey || event.altKey || event.target.tagName === 'SELECT') return;
  if (event.key === 'Escape' && narrow.matches && !sidebar.hidden) {
    byId('close').click();
    return;
  }
  const id = shortcuts.get(event.key);
  if (id) { event.preventDefault(); byId(id).click(); }
});
new ResizeObserver(redraw).observe(stage);
redraw();
