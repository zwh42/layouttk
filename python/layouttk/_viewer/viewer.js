// Shared by layouttk view html and write_viewer. No network or telemetry.
(() => {
'use strict';
const get = id => document.getElementById(id);
const svg = get('drawing'), root = get('root-cell'), cell = get('cell'), depth = get('depth');
const selection = get('zoom-selection'), line = get('ruler'), status = get('status');
// A dark underlay keeps the white ruler and selection visible on bright fills.
function withHalo(node) {
  const halo = node.cloneNode(false);
  halo.removeAttribute('id');
  halo.setAttribute('class', 'halo');
  node.before(halo);
  return (attr, value) => {
    halo.setAttribute(attr, value);
    node.setAttribute(attr, value);
  };
}
const setSelection = withHalo(selection), setLine = withHalo(line);
const edges = get('edges'), labels = get('labels'), opacity = get('opacity');
let originX = BigInt(svg.dataset.originX || 0), originY = BigInt(svg.dataset.originY || 0);
const dbu = Number(svg.dataset.dbuMeters), fmt = n => Number(n.toPrecision(7)).toString();
const point = (x, y) => new DOMPoint(x, y);
const viewBox = () => ['x','y','width','height'].map(k => svg.viewBox.baseVal[k]);
const initial = viewBox();
const scenePoint = e => point(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
const name = () => cell ? cell.selectedOptions[0].textContent : get('cell-title').textContent;
const small = matchMedia('(max-width: 720px)');
let mode = 'pan', drag = null, start = null, area = null, renderStatus;
const zh = {
  'System': '跟随系统', 'Language': '语言', 'View tools': '视图工具',
  'Cell': '单元', 'Depth': '层级', 'All levels': '全部', 'Grid step': '网格',
  'Layers': '图层', 'Find layers': '查找图层', 'Color': '颜色', 'Pattern': '填充',
  'All': '全显', 'None': '全隐', 'Only': '仅显示', 'Hide': '隐藏',
  'No matching layers': '没有匹配的图层', 'Empty layout': '没有图层',
  'Enter 1 or 1/0 1/10. Press Enter to show only matches.': '输入 1 或 1/0 1/10，按回车只显示匹配的图层。',
  'Fill': '填充', 'Fill opacity': '填充不透明度', 'Edges': '轮廓', 'Labels': '文字',
  'dense dots': '密点', 'hatch': '斜线', 'back hatch': '反斜线', 'vertical': '竖线',
  'horizontal': '横线', 'crosshatch': '交叉线', 'grid': '网格', 'dots': '点状',
  'solid': '实心', 'outline': '轮廓',
  'Pan': '平移', 'Drag to pan': '拖动平移', 'Measure': '测量', 'Measure two points (M)': '测量两点距离 (M)',
  'Box zoom': '框选放大', 'Zoom to a rectangle (Shift-drag)': '框选放大（按住 Shift 拖动）',
  'Select area': '框选区域', 'Select DBU bounds (R)': '框选 DBU 坐标区域 (R)',
  'Fit': '适合窗口', 'Fit cell (F)': '适合窗口 (F)', 'Zoom in': '放大', 'Zoom out': '缩小',
  'Area · DBU': '区域 · DBU', 'Clear area': '清除选区', 'Copy bounds': '复制坐标',
  'Copy MCP': '复制 MCP 参数', 'Copy arguments for layout_svg without the file path': '复制 layout_svg 参数，不含文件路径',
  'Copy with Ctrl+C or Cmd+C': '按 Ctrl+C 或 ⌘C 复制',
  'Drag to pan · Scroll to zoom · Double-click to inspect': '拖动平移 · 滚轮缩放 · 双击查看对象',
  'Drag to pan · Pinch to zoom': '单指拖动平移 · 双指缩放',
  'Select the first point': '请选择起点', 'Select the second point': '请选择终点',
  'Drag a rectangle to zoom': '拖动框选要放大的区域',
  'Drag to select an area in DBU': '拖动框选区域，读取 DBU 坐标',
  'Paste bounds in the desktop app with Ctrl+J or ⌘J': '在桌面应用按 Ctrl+J 或 ⌘J 粘贴坐标',
  'Show a layer to copy MCP arguments': '显示至少一个图层后可复制 MCP 参数',
  'Choose all levels to copy MCP arguments': '将层级设为全部后可复制 MCP 参数',
  'Bounds copied': '坐标已复制', 'Add the source path before calling layout_svg': '已复制参数，调用 layout_svg 前请补上源文件路径',
  'Outside the supported coordinate range': '坐标超出支持的范围',
  'No shape at this point': '此处没有图形',
  'polygon': '多边形', 'polyline': '路径', 'circle': '圆', 'rect': '矩形', 'text': '文字',
  'layer': '图层', 'vertices': '个顶点',
};
const language = get('language');
const key = 'layouttk.language';
let chinese = false;
function t(source) { return chinese && Object.hasOwn(zh, source) ? zh[source] : source; }
function message(source) {
  renderStatus = typeof source === 'function' ? source : () => t(source);
  status.textContent = status.title = renderStatus();
}
function idle() {
  if (mode === 'measure') message('Select the first point');
  else if (mode === 'box-zoom') message('Drag a rectangle to zoom');
  else if (mode === 'region') message('Drag to select an area in DBU');
  else message(matchMedia('(pointer: coarse)').matches ? 'Drag to pan · Pinch to zoom'
    : 'Drag to pan · Scroll to zoom · Double-click to inspect');
}
function localize() {
  const lang = language.value === 'system' ? navigator.language : language.value;
  chinese = /^zh\b/i.test(lang);
  document.documentElement.lang = chinese ? 'zh-CN' : 'en';
  for (const item of document.querySelectorAll('[data-i18n]')) item.textContent = t(item.dataset.i18n);
  for (const item of document.querySelectorAll('[data-tip]')) {
    item.title = t(item.dataset.tip);
    item.setAttribute('aria-label', item.title);
  }
  search.placeholder = t('Find layers');
  search.setAttribute('aria-label', search.placeholder);
  search.title = t('Enter 1 or 1/0 1/10. Press Enter to show only matches.');
  get('fallback').setAttribute('aria-label', t('Copy with Ctrl+C or Cmd+C'));
  for (const row of rows) {
    row.color.setAttribute('aria-label', t('Color') + ' ' + row.pair);
    if (row.pattern) {
      row.pattern.setAttribute('aria-label', t('Pattern') + ' ' + row.pair);
      for (const option of row.pattern.options) option.textContent = t(option.value);
    }
  }
  filterLayers();
  if (renderStatus) message(renderStatus);
}
try {
  const stored = localStorage.getItem(key);
  if (['system','en','zh-CN'].includes(stored)) language.value = stored;
} catch { /* Some browsers disable storage for local files. */ }
language.onchange = () => {
  try { localStorage.setItem(key, language.value); } catch { /* session only */ }
  localize();
};

function sidebar(open) {
  document.body.classList.toggle('collapsed', !open);
  get('panel').setAttribute('aria-expanded', String(open));
}
get('panel').onclick = () => sidebar(document.body.classList.contains('collapsed'));
small.addEventListener('change', () => sidebar(!small.matches));
sidebar(!small.matches);
document.body.classList.toggle('hierarchical', Boolean(root));
get('dbu').textContent = fmt(dbu * 1e9) + ' nm/DBU';

function physical(n) {
  const nm = n * dbu * 1e9;
  if (nm >= 1e6) return fmt(nm / 1e6) + ' mm';
  return nm >= 1000 ? fmt(nm / 1000) + ' µm' : fmt(nm) + ' nm';
}
function scaleBar() {
  const pixels = svg.getScreenCTM()?.a;
  if (!Number.isFinite(pixels) || pixels <= 0) return;
  const span = Math.min(110, svg.clientWidth / 3) / pixels;
  const base = 10 ** Math.floor(Math.log10(span));
  const n = base * (span >= 5 * base ? 5 : span >= 2 * base ? 2 : 1);
  const scale = get('scale');
  scale.style.width = (n * pixels) + 'px';
  scale.textContent = physical(n);
}
new ResizeObserver(scaleBar).observe(svg);
function setView(v) {
  if (!v.every(Number.isFinite) || Math.min(v[2], v[3]) <= 0) return;
  svg.setAttribute('viewBox', v.join(' '));
  scaleBar();
}
function fit() {
  setView(cell ? cell.selectedOptions[0].dataset.view.split(' ').map(Number) : initial);
}
function limited(id, n) {
  const key = id + '-depth-' + n;
  if (get(key)) return key;
  const group = get(id).cloneNode(true);
  group.id = key;
  for (const ref of group.querySelectorAll('use[data-cell]')) {
    const child = ref.dataset.cell;
    ref.setAttribute('href', '#' + (n === 0 ? 'box-' + child : limited(child, n - 1)));
  }
  get('depth-cache').append(group);
  return key;
}
function selectCell(reset = true) {
  if (!cell) return;
  get('depth-cache').replaceChildren();
  const id = cell.value, n = depth.value;
  const data = cell.selectedOptions[0].dataset;
  originX = BigInt(data.originX);
  originY = BigInt(data.originY);
  root.setAttribute('href','#' + (n === '' ? id : limited(id, Number(n))));
  svg.setAttribute('aria-label', name());
  get('cell-title').textContent = get('cell-title').title = name();
  document.title = name() + ' · layouttk';
  if (reset) setMode('pan');
  else if (area) describeArea();
}
if (cell) {
  cell.onchange = () => { selectCell(); fit(); };
  depth.onchange = () => selectCell(false);
}
get('fit').onclick = fit;
function zoom(factor, at) {
  const [x,y,w,h] = viewBox();
  at ??= point(x + w/2, y + h/2);
  const base = cell ? Number(cell.selectedOptions[0].dataset.view.split(' ')[2]) : initial[2];
  if (w * factor < base * 1e-10 || w * factor > base * 1000) return;
  setView([at.x + (x-at.x)*factor, at.y + (y-at.y)*factor, w*factor, h*factor]);
}
get('in').onclick = () => zoom(0.8);
get('out').onclick = () => zoom(1.25);
svg.addEventListener('wheel', e => {
  e.preventDefault();
  if (!drag) zoom(Math.exp(Math.sign(e.deltaY) * 0.15), scenePoint(e));
}, {passive:false});
function resetArea() {
  area = null;
  setSelection('visibility','hidden');
  get('bounds').hidden = mode !== 'region';
  get('window').value = '';
  get('agent').disabled = get('copy').disabled = get('fallback').hidden = true;
}
function setMode(next) {
  endDrag();
  mode = next;
  start = null;
  setLine('visibility','hidden');
  resetArea();
  for (const id of ['pan','measure','box-zoom','region']) {
    get(id).setAttribute('aria-pressed', String(mode === id));
  }
  svg.classList.toggle('crosshair', mode !== 'pan');
  idle();
}
for (const id of ['pan','measure','box-zoom','region']) {
  get(id).onclick = () => {
    setMode(mode === id ? 'pan' : id);
    svg.focus({preventScroll:true});
  };
}
function ruler(p) {
  setLine('x1',start.x); setLine('y1',start.y);
  setLine('x2',p.x); setLine('y2',p.y);
  setLine('visibility','visible');
  const dx = p.x-start.x, dy = start.y-p.y, distance = Math.hypot(dx,dy);
  message(() => fmt(distance) + ' DBU · ' + fmt(distance*dbu*1e6) +
    ' µm · Δx ' + fmt(dx) + ' · Δy ' + fmt(dy));
}

// Both renderers invert Y and may subtract a per-cell origin. Restore
// that translation with integers, even beyond the exact range of Number.
function dbuPoint(x, y) {
  if (!Number.isSafeInteger(x) || !Number.isSafeInteger(y)) return null;
  const result = [originX + BigInt(x), originY - BigInt(y)];
  return result.every(n => n >= -(1n << 63n) && n < (1n << 63n)) ? result : null;
}
function rectangle(a, b) {
  const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
  const w = Math.abs(a.x-b.x), h = Math.abs(a.y-b.y);
  setSelection('x', x); setSelection('y', y);
  setSelection('width', w); setSelection('height', h);
  setSelection('visibility', 'visible');
  return [x,y,w,h];
}
function describeArea() {
  get('fallback').hidden = true;
  const partial = depth && depth.value !== '';
  get('agent').disabled = !shown || partial;
  if (partial) message('Choose all levels to copy MCP arguments');
  else if (!shown) message('Show a layer to copy MCP arguments');
  else message('Paste bounds in the desktop app with Ctrl+J or ⌘J');
}
function commitArea(a, b) {
  const x0 = Math.floor(Math.min(a.x,b.x)), x1 = Math.ceil(Math.max(a.x,b.x));
  const y0 = Math.floor(Math.min(a.y,b.y)), y1 = Math.ceil(Math.max(a.y,b.y));
  const lower = dbuPoint(x0,y1), upper = dbuPoint(x1,y0);
  if (!lower || !upper || x1 <= x0 || y1 <= y0) {
    message('Outside the supported coordinate range');
    return;
  }
  rectangle(point(x0,y0),point(x1,y1));
  area = [lower, upper];
  get('window').value = area.flat().join(',');
  get('copy').disabled = false;
  describeArea();
}
async function copy(agent) {
  if (!area || (agent && get('agent').disabled)) return;
  const pairs = rows.filter(r => r.show.checked).map(r => r.pair.split('/').map(Number));
  // Keep 64-bit DBU corners as JSON integers, without rounding via Number.
  const text = agent ? '{"cell":' + JSON.stringify(name()) + ',"svg_window":[[' +
    area[0].join(',') + '],[' + area[1].join(',') + ']],"layers":' + JSON.stringify(pairs) +
    (labels.checked ? '}' : ',"labels":false}')
    : get('window').value;
  const fallback = get('fallback');
  const previous = area;
  try {
    await navigator.clipboard.writeText(text);
    if (previous !== area) return;
    fallback.hidden = true;
    message(agent ? 'Add the source path before calling layout_svg' : 'Bounds copied');
  } catch {
    if (previous !== area) return;
    fallback.value = text;
    fallback.hidden = false;
    fallback.focus();
    fallback.select();
    message('Copy with Ctrl+C or Cmd+C');
  }
}
get('copy').onclick = () => copy(false);
get('agent').onclick = () => copy(true);
// Avoid a late caret placement in WebKit after the select event.
for (const field of [get('window'), get('fallback')]) {
  field.onmousedown = e => {
    if (e.button !== 0) return;
    e.preventDefault();
    field.focus();
    field.select();
  };
  field.onfocus = () => field.select();
}
get('clear').onclick = () => { setMode('pan'); svg.focus(); };

// The first pointer owns the drag. A second touch cancels its rectangle
// and zooms about the two-finger midpoint, without committing a selection.
const touches = new Map();
let pinch = null;
function fingers() {
  const [a,b] = touches.values();
  return {center:point((a.x+b.x)/2,(a.y+b.y)/2), distance:Math.hypot(a.x-b.x,a.y-b.y)};
}
function endDrag() {
  drag = null;
  svg.classList.remove('panning');
  if (!area) setSelection('visibility','hidden');
}
function release(e) {
  touches.delete(e.pointerId);
  if (touches.size < 2) pinch = null;
  if (drag?.id === e.pointerId) endDrag();
}
svg.addEventListener('pointerdown', e => {
  if (small.matches && !document.body.classList.contains('collapsed')) {
    sidebar(false);
    return;
  }
  if (e.button !== 0) return;
  if (e.pointerType === 'touch') {
    touches.set(e.pointerId,point(e.clientX,e.clientY));
    svg.setPointerCapture(e.pointerId);
    if (touches.size > 1) {
      endDrag();
      pinch = fingers();
      return;
    }
  }
  if (mode === 'measure') {
    const p = scenePoint(e);
    if (start) { ruler(p); start=null; }
    else { start=p; setLine('visibility','hidden'); message('Select the second point'); }
    return;
  }
  if (drag) return;
  if (area) {
    resetArea();
    idle();
  }
  const select = mode === 'box-zoom' || mode === 'region' || e.shiftKey;
  drag = {id:e.pointerId, x:e.clientX, y:e.clientY, box:viewBox(),
          matrix:svg.getScreenCTM().inverse(), select};
  svg.classList.toggle('panning', !select);
  svg.setPointerCapture(e.pointerId);
});
svg.addEventListener('pointermove', e => {
  if (touches.has(e.pointerId)) touches.set(e.pointerId,point(e.clientX,e.clientY));
  if (pinch) {
    const now = fingers();
    if (pinch.distance > 2 && now.distance > 2) {
      zoom(pinch.distance/now.distance,now.center.matrixTransform(svg.getScreenCTM().inverse()));
    }
    pinch = now;
    return;
  }
  const cursor = scenePoint(e), position = dbuPoint(Math.round(cursor.x), Math.round(cursor.y));
  get('point').textContent = position ? 'X ' + position[0] + '   Y ' + position[1] + ' DBU' : '';
  if (drag && drag.id === e.pointerId) {
    const a = point(drag.x,drag.y).matrixTransform(drag.matrix);
    const b = point(e.clientX,e.clientY).matrixTransform(drag.matrix);
    if (drag.select) {
      rectangle(a, b);
      message(() => physical(Math.abs(a.x-b.x)) + ' × ' + physical(Math.abs(a.y-b.y)));
    } else {
      const [x,y,w,h] = drag.box;
      setView([x+a.x-b.x,y+a.y-b.y,w,h]);
    }
  } else if (mode === 'measure' && start) ruler(cursor);
});
svg.addEventListener('pointerup', e => {
  if (drag?.select && drag.id === e.pointerId) {
    if (Math.abs(e.clientX-drag.x) >= 4 && Math.abs(e.clientY-drag.y) >= 4) {
      const a = point(drag.x,drag.y).matrixTransform(drag.matrix);
      const b = point(e.clientX,e.clientY).matrixTransform(drag.matrix);
      if (mode === 'region') commitArea(a,b);
      else { setView(rectangle(a,b)); idle(); }
    } else idle();
  }
  release(e);
});
svg.addEventListener('pointerleave', () => { get('point').textContent = ''; });
svg.addEventListener('pointercancel', release);
svg.addEventListener('lostpointercapture', release);

// SVG retargets events on use instances to the outer use. Follow the source
// definitions in reverse paint order, keeping the actual owning cell name.
function inspect(node, p, cellName) {
  const transforms = node.transform?.baseVal;
  for (let i=0; i<transforms?.numberOfItems; i++) {
    p = p.matrixTransform(transforms.getItem(i).matrix.inverse());
  }
  if (node.tagName === 'use') {
    const id = node.getAttribute('href').slice(1);
    return inspect(get(id),point(p.x-node.x.baseVal.value,p.y-node.y.baseVal.value),cellName);
  }
  if (node.tagName === 'g') {
    cellName = node.dataset.cellName || cellName;
    for (let i=node.children.length-1; i>=0; --i) {
      const hit = inspect(node.children[i],p,cellName);
      if (hit) return hit;
    }
    return;
  }
  const tag = node.dataset.layer;
  if (!tag || svg.style.getPropertyValue('--'+node.getAttribute('class')+'-display') === 'none') return;
  let hit;
  if (node.tagName === 'text') {
    if (!labels.checked) return;
    const b = node.getBBox();
    hit = p.x >= b.x && p.y >= b.y && p.x <= b.x+b.width && p.y <= b.y+b.height;
  } else if (node.tagName === 'polyline') hit = node.isPointInStroke(p);
  else hit = node.isPointInFill(p);
  if (hit) return {node, tag, cellName};
}
svg.addEventListener('dblclick', e => {
  if (mode !== 'pan') return;
  const p = scenePoint(e), group = e.target.closest('g[data-layer]');
  const result = root ? inspect(root,point(p.x,-p.y),'') :
    group ? {node:e.target, tag:group.dataset.layer.replace('-','/'), cellName:name()} : null;
  if (!result) { message('No shape at this point'); return; }
  const {node, tag, cellName} = result;
  message(() => {
    const detail = node.points ? ' · '+node.points.numberOfItems+' '+t('vertices') :
      node.tagName === 'text' ? ' · '+node.textContent : '';
    return cellName+' · '+t(node.tagName)+' · '+t('layer')+' '+tag+detail;
  });
});

document.addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
  if (e.key === 'Escape') {
    if (e.target === search && search.value) return;
    if (small.matches) sidebar(false);
    setMode('pan');
    svg.focus();
    return;
  }
  if (e.target.matches('input,textarea,select')) return;
  switch (e.key.toLowerCase()) {
    case '/': sidebar(true); search.focus(); break;
    case 'r': get('region').click(); break;
    case 'm': get('measure').click(); break;
    case '+': case '=': zoom(0.8); break;
    case '-': zoom(1.25); break;
    case 'home': case 'f': fit(); break;
    default: {
      const shifts = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
      if (!(e.key in shifts) || e.target !== svg) return;
      const [x,y,w,h] = viewBox(), [dx,dy] = shifts[e.key];
      setView([x+dx*w/10,y+dy*h/10,w,h]);
    }
  }
  e.preventDefault();
});

const search = get('find');
const groups = new Map();
if (!root) {
  for (const group of svg.querySelectorAll('g[data-layer]')) groups.set(group.dataset.layer, group);
}
const rows = Array.from(document.querySelectorAll('.layer'), row => {
  const layer = row.dataset.layer, [show,color,pattern] = row.querySelectorAll('input,select');
  const pair = row.querySelector('label').textContent.trim();
  if (pattern) for (const option of pattern.options) option.value = option.textContent;
  function update() {
    row.classList.toggle('off', !show.checked);
    if (!root) {
      const group = groups.get(layer);
      group.style.display = show.checked ? '' : 'none';
      group.setAttribute('fill', color.value);
      group.style.setProperty('--edge', edges.checked ? color.value : 'none');
      return;
    }
    svg.style.setProperty('--'+layer+'-display',show.checked ? 'inline' : 'none');
    svg.style.setProperty('--'+layer+'-color',color.value);
    const outline = pattern.value === 'outline';
    const fill = pattern.value === 'solid' ? color.value : outline ? 'none' :
      'url(#'+layer+'-'+pattern.value.replaceAll(' ','-')+')';
    svg.style.setProperty('--'+layer+'-fill',fill);
    svg.style.setProperty('--'+layer+'-edge',outline || edges.checked ? color.value : 'none');
    svg.style.setProperty('--'+layer+'-wire',outline ? color.value : fill);
    if (outline) svg.style.removeProperty('--'+layer+'-wire-filter');
    else svg.style.setProperty('--'+layer+'-wire-filter','none');
  }
  show.onchange = () => { update(); countLayers(); };
  color.oninput = update;
  if (pattern) pattern.onchange = update;
  update();
  return {row, pair, show, color, pattern, update};
});
edges.onchange = () => { for (const row of rows) row.update(); };
opacity.oninput = () => {
  get('amount').textContent = opacity.value + '%';
  svg.style.setProperty('--opacity', opacity.valueAsNumber / 100);
};
labels.onchange = () => {
  if (labels.checked) svg.style.removeProperty('--labels-display');
  else svg.style.setProperty('--labels-display','none');
  if (area) describeArea();
};
labels.parentElement.hidden = !svg.querySelector('text');
opacity.oninput();
labels.onchange();
let shown = 0;
function countLayers() {
  shown = rows.reduce((n,r) => n + Number(r.show.checked), 0);
  get('layer-count').textContent = shown + '/' + rows.length;
  if (area) describeArea();
}
function filterLayers() {
  const terms = new Set(search.value.split(/[\s,，]+/).filter(Boolean));
  let matches = 0;
  for (const {pair, row} of rows) {
    const layer = pair.split('/')[0];
    row.hidden = terms.size > 0 && !terms.has(pair) && !terms.has(layer) && !terms.has(layer+'/');
    if (!row.hidden) matches++;
  }
  const empty = get('no-layers');
  empty.hidden = matches > 0;
  empty.textContent = t(rows.length ? 'No matching layers' : 'Empty layout');
  get('show').textContent = t(terms.size ? 'Only' : 'All');
  get('hide').textContent = t(terms.size ? 'Hide' : 'None');
  get('show').disabled = get('hide').disabled = !matches;
}
function toggleLayers(visible) {
  if (get('show').disabled) return;
  for (const {row, show, update} of rows) {
    const next = visible ? !row.hidden : row.hidden && show.checked;
    if (show.checked !== next) { show.checked = next; update(); }
  }
  countLayers();
}
get('show').onclick = () => toggleLayers(true);
get('hide').onclick = () => toggleLayers(false);
search.oninput = filterLayers;
search.onkeydown = e => {
  if (e.key === 'Enter' && !e.isComposing && !get('show').disabled) {
    toggleLayers(true);
    if (small.matches) sidebar(false);
    svg.focus();
  }
};
localize();
selectCell();
countLayers();
idle();
})();
