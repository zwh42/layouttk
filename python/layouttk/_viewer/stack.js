const $ = id => document.getElementById(id);
// Capture the pristine document before inserting labels and controls. Keep
// the mesh in its existing text node so a large model isn't duplicated.
const source = $('model').textContent;
const marker = ['layouttk', 'mesh', 'placeholder'].join(':');
$('model').textContent=marker;
const [beforeModel, afterModel] = document.documentElement.outerHTML.split(marker);
$('model').textContent=source;
const model = JSON.parse(source);
const {layers, dbu_nm:dbu} = model;
const span = Math.max(...model.size), spanNm = span*dbu;
const size = model.size.map(v => v/span);
const origin = model.origin.map(BigInt);
const narrow = matchMedia('(max-width: 820px)');
const homeYaw = (size[0] < size[1] ? 62 : 28) * Math.PI/180;
const defaultThickness = .14 * spanNm / Math.max(4,layers.length);
let yaw, tilt, zoom, pan, projection, active, cut, draft, drawMesh, gl;
let needsDraw=false, heightLabel, depth=0;
let language=navigator.language.startsWith('zh') ? 'zh-CN' : 'en';

const zh = {
  'Layer controls':'图层面板', 'Camera':'视角', 'Language':'语言',
  'Cross section (X)':'剖切 (X)', 'Section':'剖切', 'Save view as PNG':'另存为 PNG',
  'Save the original HTML with all included layers':'保存原始 HTML，包含所有已载入的图层',
  'Layer stack':'层叠设置', 'Restore layers and camera':'恢复图层与视角', 'Reset':'重置',
  'Load layer heights from JSON':'从 JSON 加载层高',
  'Save current layer heights as JSON':'将当前层高保存为 JSON',
  'Use a JSON array of heights for every layer (up to 1 MiB).':'请使用覆盖所有图层的层高 JSON 数组（最多 1 MiB）。',
  'Enter an exact DBU position':'输入精确的 DBU 位置', 'Cut position in DBU':'剖切位置（DBU）',
  'Draw a section line at any angle':'绘制任意角度的剖切线',
  'Drag a line on the top view':'在俯视图中拖出剖切线', 'Cancel':'取消',
  'Drag from A to B · Esc to cancel':'从 A 拖到 B · 按 Esc 取消',
  'Offset from the drawn line in DBU':'相对所画直线的偏移量（DBU）',
  'Enter an integer inside the DBU window.':'请输入窗口内的整数 DBU 坐标。',
  'Illustrative heights':'示意层高', 'Supplied heights':'指定层高', 'Edited heights':'已调整层高',
  'Explode':'展开', 'Z scale':'Z 缩放', 'Translucent':'半透明', 'Grid':'网格',
  'Layers':'图层', 'All':'全选', 'None':'清空', 'Find a layer':'查找图层',
  'No matching layers':'没有匹配的图层', 'Show all layers':'显示所有图层',
  'Isolate':'仅显示此层', 'Deselect layer':'取消选择', 'Bottom (nm)':'底面高度 (nm)',
  'Thickness (nm)':'厚度 (nm)', 'Opacity':'不透明度', 'Visibility':'显示', 'Color':'颜色',
  'Orbit view (1)':'立体视图 (1)', 'Top view (2)':'俯视图 (2)', 'Front view (3)':'正视图 (3)',
  'Top':'俯视', 'Front':'正视', 'Fit view (F)':'适应窗口 (F)', 'Zoom out':'缩小', 'Zoom in':'放大',
  'Cross section':'截面', 'Show the other side':'保留另一侧', 'Close section':'关闭剖切',
  'Cut position':'剖切位置', 'shapes':'个图形', 'shape':'个图形', 'per DBU':'/ DBU',
  'Width':'宽度',
  'Drag to orbit, Shift-drag to pan, scroll to zoom':'拖动旋转，Shift 拖动平移，滚轮缩放',
  'Drag to orbit · Shift-drag to pan · Scroll to zoom':'拖动旋转 · Shift 拖动平移 · 滚轮缩放',
  'Drag to orbit · Pinch to zoom':'拖动旋转 · 双指缩放',
  'Layer / type':'图层 / 类型', 'Shapes':'图形数',
  'Enter a finite height and positive thickness.':'请填写有效高度和正厚度。',
  'Graphics context lost. Reload this file to retry.':'图形上下文已丢失，请重新载入文件。',
  'Software rendering':'软件渲染',
};
const tr = text => language === 'zh-CN' ? zh[text] || text : text;
const number = (v, digits=4) => Number(v.toPrecision(digits)).toString();
const lengthText = n => Math.abs(n)>=1e6 ? number(n/1e6)+' mm' :
  Math.abs(n)>=1000 ? number(n/1000)+' µm' : number(n)+' nm';
const color = hex => [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)/255);
const dbuAt = (i, v) => String(origin[i] + BigInt(Math.round(v*span)));
function tip(el, text) {
  if (el.id!=='scene') el.title = text;
  el.setAttribute('aria-label', text);
}
function pressed(el, value) { el.setAttribute('aria-pressed', String(value)); }
function updateLanguage() {
  document.documentElement.lang = language;
  $('language').value=language;
  for (const el of document.querySelectorAll('[data-i18n]')) el.textContent=tr(el.dataset.i18n);
  for (const el of document.querySelectorAll('[data-tip]')) tip(el,tr(el.dataset.tip));
  $('find').placeholder=tr('Find a layer');
  $('extent').textContent=model.size.map(v => lengthText(v*dbu)).join(' × ');
  $('dbu').textContent=number(dbu,6)+' nm '+tr('per DBU');
  for (const l of layers) {
    tip(l.eye,tr('Visibility')+' '+l.id);
    tip(l.swatch,tr('Color')+' '+l.id);
    tip(l.choose,l.title+' · '+l.shapes+' '+tr(l.shapes===1?'shape':'shapes'));
  }
  updateVisibility();
  updateStatus();
  invalidate();
}

function updateStatus() {
  $('heights').textContent=tr(heightLabel);
  const actions=draft ? 'Drag from A to B · Esc to cancel' :
    narrow.matches?'Drag to orbit · Pinch to zoom':'Drag to orbit · Shift-drag to pan · Scroll to zoom';
  $('status').textContent=(gl?'':tr('Software rendering')+' · ')+tr(actions);
  tip($('scene'),tr(draft ? 'Drag a line on the top view' : $('scene').dataset.tip));
}
function panel(on) {
  $('layers').hidden=!on;
  $('panel').setAttribute('aria-expanded',String(on));
  document.body.classList.toggle('collapsed',!on);
}
function setFields(l) {
  $('bottom').value=l.bottom;
  $('thickness').value=l.thickness;
  $('alpha').value=Math.round(l.alpha*100);
  $('opacity').textContent=$('alpha').value+'%';
}
function select(l) {
  if (active) {
    active.row.classList.remove('active');
    pressed(active.choose,false);
  }
  active=l;
  $('editor').hidden=!l;
  if (l) {
    l.row.classList.add('active');
    pressed(l.choose,true);
    $('selected').textContent=l.title;
    setFields(l);
    panel(true);
    if (l.row.hidden) {
      $('find').value='';
      filter();
    }
    l.row.scrollIntoView({block:'nearest'});
  }
  invalidate();
}

function updateVisibility() {
  let count=0, shapes=0;
  for (const l of layers) {
    if (l.visible) { count++; shapes+=l.shapes; }
    l.row.classList.toggle('off',!l.visible);
    pressed(l.eye,l.visible);
  }
  $('empty').hidden=count>0;
  $('count').textContent=count+' / '+layers.length;
  $('shapes').textContent=shapes.toLocaleString(language)+' '+tr(shapes===1?'shape':'shapes');
  invalidate();
}
function setAlpha(l,value) {
  l.alpha=value;
  l.row.classList.toggle('faded', value<1);
  l.choose.firstElementChild.dataset.alpha=Math.round(value*100)+'%';
}
function show(test) {
  for (const l of layers) l.visible=test(l);
  updateVisibility();
}
function filter() {
  const terms=$('find').value.toLowerCase().split(/[\s,，]+/).filter(Boolean);
  for (const l of layers) {
    l.row.hidden=terms.length>0 && !terms.some(t=>l.title.toLowerCase().includes(t));
  }
  $('no-match').hidden=layers.some(l=>!l.row.hidden);
}
function initLayers() {
  const fragment=document.createDocumentFragment();
  layers.forEach((l,i) => {
    l.points.forEach(p => { p[0]/=span; p[1]/=span; });
    l.id=l.pair.join('/');
    l.title=l.name ? l.name+' · '+l.id : l.id;
    l.initial=model.stack ? model.stack[i] : {bottom_nm:i*defaultThickness,thickness_nm:defaultThickness};
    // Large boundary masks can obscure the entire device. Keep them visible
    // and editable, with the reduced opacity shown beside the pair.
    let twiceArea=0;
    edges(l,(a,b)=>{
      const p=l.points[a], q=l.points[b];
      twiceArea+=p[0]*q[1]-p[1]*q[0];
    });
    const coverage=twiceArea/(2*size[0]*size[1]);
    l.initialAlpha=i>0 && !model.stack && coverage>=.35 ? .15 : 1;
    const row=$('layer-row').content.firstElementChild.cloneNode(true);
    l.row=row;
    l.eye=row.querySelector('.eye');
    l.swatch=row.querySelector('input');
    l.choose=row.querySelector('.select');
    row.dataset.layer=l.id;
    l.choose.firstElementChild.textContent=l.title;
    l.choose.lastElementChild.textContent=l.shapes.toLocaleString();
    l.eye.onclick=() => { l.visible=!l.visible; updateVisibility(); };
    l.swatch.oninput=() => { l.rgb=color(l.swatch.value); invalidate(); };
    l.choose.onclick=() => select(active===l ? null : l);
    l.choose.ondblclick=() => { select(l); show(other=>other===l); };
    fragment.prepend(row);
  });
  $('rows').append(fragment);
}

function arrange() {
  const factor=2**Number($('scale').value);
  const separation=Number($('spread').value)/100;
  $('gap').textContent=$('spread').value+'%';
  $('factor').textContent=number(factor,3)+'×';
  const min=Math.min(...layers.map(l=>l.bottom));
  depth=0;
  for (const [i,l] of layers.entries()) {
    l.z=(l.bottom-min)/spanNm*factor + i*separation/Math.max(1,layers.length-1);
    l.h=l.thickness/spanNm*factor;
    depth=Math.max(depth,l.z+l.h);
  }
  invalidate();
}
function reorderLayers() {
  layers.sort((a,b)=>a.bottom-b.bottom || a.pair[0]-b.pair[0] || a.pair[1]-b.pair[1]);
  for (const l of layers) $('rows').prepend(l.row);
  if (active) active.row.scrollIntoView({block:'nearest'});
}
function validHeight(z,h) {
  return Number.isFinite(z) && Number.isFinite(h) && Number.isFinite(z+h) &&
    h>0 && z+h>z;
}
function fitsHeight(low,high) {
  return Number.isFinite(Math.fround((high-low)/spanNm*128));
}
function changeHeight() {
  const z=$('bottom').valueAsNumber, h=$('thickness').valueAsNumber;
  const low=Math.min(...layers.map(l=>l===active ? z : l.bottom));
  const high=Math.max(...layers.map(l=>l===active ? z+h : l.bottom+l.thickness));
  if (!validHeight(z,h) || !fitsHeight(low,high) || Math.fround(h/spanNm/8)===0) {
    $('status').textContent=tr('Enter a finite height and positive thickness.');
    setFields(active);
    return;
  }
  active.bottom=z;
  active.thickness=h;
  heightLabel='Edited heights';
  reorderLayers();
  updateStatus();
  arrange();
}

// The same small JSON file is accepted by the CLI. Validate all entries
// before applying any, so a missing pair cannot partially change the stack.
async function loadStack(file) {
  if (!file) return;
  const error=$('stack-error');
  error.hidden=true;
  try {
    if (file.size>1048576) throw Error();
    const entries=JSON.parse(await file.text());
    if (!Array.isArray(entries) || !entries.length || entries.length>4096) throw Error();
    const heights=new Map();
    for (const item of entries) {
      const {layer,bottom_nm,thickness_nm}=item;
      if (Object.keys(item).length!==3 || !Array.isArray(layer) || layer.length!==2 ||
          !layer.every(v=>Number.isInteger(v) && v>=0 && v<=4294967295) ||
          !validHeight(bottom_nm,thickness_nm)) throw Error();
      const id=layer.join('/');
      if (heights.has(id)) throw Error();
      heights.set(id,item);
    }
    const stack=layers.map(l=>heights.get(l.id));
    const low=Math.min(...stack.map(h=>h.bottom_nm));
    const high=Math.max(...stack.map(h=>h.bottom_nm+h.thickness_nm));
    if (!fitsHeight(low,high) || stack.some(h=>Math.fround(h.thickness_nm/spanNm/8)===0)) throw Error();
    layers.forEach((l,i)=>{
      l.bottom=stack[i].bottom_nm;
      l.thickness=stack[i].thickness_nm;
      setAlpha(l,1);
    });
  } catch {
    error.textContent=tr('Use a JSON array of heights for every layer (up to 1 MiB).');
    error.hidden=false;
    return;
  }
  $('scale').value=$('spread').value=0;
  heightLabel='Supplied heights';
  reorderLayers();
  if (active) setFields(active);
  updateStatus();
  arrange();
  fit();
}
function saveStack() {
  const entries=layers.map(l=>({layer:l.pair,bottom_nm:l.bottom,thickness_nm:l.thickness}));
  download('stack.json',new Blob([JSON.stringify(entries,null,2)+'\n'],{type:'application/json'}));
}

function drawMode(enabled) {
  draft=enabled ? {near:projection.near} : null;
  $('line-controls').hidden=!enabled;
  $('stage').classList.toggle('drawing',enabled);
  for (const id of ['slice','position','flip','snapshot']) $(id).disabled=enabled;
  pressed($('oblique'),enabled || cut?.axis===2);
  $('hint').hidden=true;
  updateStatus();
  invalidate();
}
function drawPoint(x,y) {
  const {center,ox,oy,scale}=projection;
  const xy=[center[0]+(x-ox)/scale,center[1]+(oy-y)/scale];
  return xy.map((v,i)=>Math.round(Math.max(0,Math.min(size[i],v))*span)/span);
}
function drawnLine(a,b) {
  const dx=b[0]-a[0], dy=b[1]-a[1], length=Math.hypot(dx,dy);
  if (!length) return null;
  const normal=[-dy/length,dx/length], along=[dx/length,dy/length];
  const base=dot2(a,normal);
  return {normal,along,base,angle:number(Math.atan2(dy,dx)*180/Math.PI)};
}

// X and Y use absolute integer DBU. A user-drawn plane slides by a signed
// DBU distance perpendicular to the original line, positive to its left.
function setCut(axis, reset=false, drawn=null) {
  const near=draft?.near || projection?.near;
  if (draft) drawMode(false);
  $('coordinate').hidden=true;
  $('position').hidden=false;
  $('profile').hidden=axis===null;
  pressed($('section'),axis!==null);
  if (axis===null) {
    cut=null;
  } else {
    const slider=$('slice');
    const direction=axis===2 ? drawn || cut.direction :
      {normal:axis?[0,1]:[1,0],along:axis?[1,0]:[0,1],base:0};
    const {normal,along,base,angle}=direction;
    if (reset) {
      const positions=[[0,0],[size[0],0],[0,size[1]],size].map(p=>(dot2(p,normal)-base)*span);
      slider.min=axis===2 ? Math.min(0,Math.ceil(Math.min(...positions))) : 0;
      slider.max=axis===2 ? Math.max(0,Math.floor(Math.max(...positions))) : model.size[axis];
      slider.value=axis===2 ? 0 : Math.floor(model.size[axis]/2);
    }
    const at=base+Number(slider.value)/span;
    const sign=reset || !cut ? (near && dot2(near,normal)>0?-1:1) : cut.sign;
    cut={axis,direction,sign,...sectionLine(size,normal,along,at)};
    for (const l of layers) l.spans=sectionSpans(l,cut);
    pressed($('x'),axis===0);
    pressed($('y'),axis===1);
    pressed($('oblique'),axis===2);
    $('position').textContent=(axis===2 ? angle+'° · Δ '+slider.value : 'XY'[axis]+' = '+dbuAt(axis,at))+' DBU';
    $('position').dataset.tip=axis===2 ? 'Offset from the drawn line in DBU' : 'Enter an exact DBU position';
    tip($('position'),tr($('position').dataset.tip));
  }
  invalidate();
}
function editPosition() {
  const input=$('coordinate');
  input.value=String((origin[cut.axis] ?? 0n)+BigInt($('slice').value));
  $('position').hidden=true;
  input.hidden=false;
  input.select();
}
function finishPosition(apply) {
  const input=$('coordinate');
  if (input.hidden || !cut) return;
  const value=input.value.trim(), axis=cut.axis;
  if (apply) {
    const relative=/^[+-]?\d{1,20}$/.test(value) ? BigInt(value)-(origin[axis] ?? 0n) : null;
    if (relative!==null && relative>=BigInt($('slice').min) && relative<=BigInt($('slice').max)) {
      $('slice').value=String(relative);
      updateStatus();
    } else $('status').textContent=tr('Enter an integer inside the DBU window.');
  }
  setCut(axis);
}
function fit() { zoom=1; pan=[0,0]; invalidate(); }
function view(id) {
  yaw=id==='orbit' ? homeYaw : 0;
  tilt=id==='top' ? Math.PI/2 : id==='front' ? 0 : Math.PI*.205;
  for (const key of ['orbit','top','front']) pressed($(key),id===key);
  fit();
}
function reset() {
  heightLabel=model.stack?'Supplied heights':'Illustrative heights';
  $('stack-error').hidden=true;
  select(null);
  for (const l of layers) {
    l.visible=true;
    setAlpha(l,l.initialAlpha);
    l.bottom=l.initial.bottom_nm;
    l.thickness=l.initial.thickness_nm;
    l.swatch.value=l.color;
    l.rgb=color(l.color);
  }
  reorderLayers();
  $('rows').scrollTop=0;
  $('find').value='';
  $('grid').checked=true;
  $('translucent').checked=false;
  $('spread').value=layers.length>1 && !model.stack ? 24 : 0;
  $('spread').disabled=layers.length===1;
  $('scale').value=0;
  filter();
  updateVisibility();
  updateStatus();
  setCut(null);
  arrange();
  view('orbit');
}

function invalidate() {
  if (needsDraw) return;
  needsDraw=true;
  requestAnimationFrame(render);
}
function canvas2d(id, ratio) {
  const canvas=$(id), w=canvas.clientWidth, h=canvas.clientHeight;
  resize(canvas,w,h,ratio);
  const ctx=canvas.getContext('2d');
  ctx.setTransform(ratio,0,0,ratio,0,0);
  ctx.clearRect(0,0,w,h);
  return ctx;
}
function resize(canvas,w,h,ratio) {
  const width=Math.max(1,Math.round(w*ratio)), height=Math.max(1,Math.round(h*ratio));
  if (canvas.width!==width || canvas.height!==height) {
    canvas.width=width; canvas.height=height;
  }
}
function line(ctx, a,b, ink, width=1) {
  ctx.strokeStyle=ink;
  ctx.lineWidth=width;
  ctx.beginPath();
  ctx.moveTo(...a);
  ctx.lineTo(...b);
  ctx.stroke();
}
function interval(target) {
  const unit=10**Math.floor(Math.log10(target));
  return (target/unit<2?1:target/unit<5?2:5)*unit;
}

function ground(cam,ratio) {
  const ctx=canvas2d('ground',ratio), p=cam.project;
  const {width:w,height:h}=cam;
  ctx.fillStyle='#0b141f';
  ctx.fillRect(0,0,w,h);
  if (!$('grid').checked || Math.abs(cam.near[2])<.06) return;
  const floor=cam.near[2]>=0 ? -.016 : cam.depth+.016;
  const step=interval(70*spanNm/cam.scale)/spanNm;
  const diagonal=Math.hypot(w,h)/(cam.scale*Math.abs(cam.near[2]));
  // Only draw grid lines near the visible footprint, even after a large zoom.
  const [ox,oy]=p(0,0,floor), u=(w/2-ox)/cam.scale, v=(oy-h/2)/cam.scale;
  const cx=cam.right[0]*u-cam.right[1]*v/cam.near[2];
  const cy=cam.right[1]*u+cam.right[0]*v/cam.near[2];
  const n=Math.min(160,Math.ceil(diagonal/step));
  for (let i=-n; i<=n; ++i) {
    const a=Math.round(cx/step)+i, b=Math.round(cy/step)+i;
    line(ctx,p(a*step,cy-diagonal,floor),p(a*step,cy+diagonal,floor),a%5?'#152230':'#1d3040');
    line(ctx,p(cx-diagonal,b*step,floor),p(cx+diagonal,b*step,floor),b%5?'#152230':'#1d3040');
  }
  ctx.setLineDash([4,5]);
  const corners=[[0,0], [size[0],0], size, [0,size[1]]].map(([x,y])=>p(x,y,floor));
  corners.forEach((q,i)=>line(ctx,q,corners[(i+1)%4],'#486578'));
  ctx.setLineDash([]);
}

function overlay(cam,ratio) {
  const ctx=canvas2d('overlay',ratio);
  const {width:w,height:h,project:p}=cam;
  if (draft?.a && draft.b) {
    const direction=drawnLine(draft.a,draft.b);
    if (direction) {
      const {normal,along,base}=direction;
      const preview=sectionLine(size,normal,along,base);
      ctx.setLineDash([5,5]);
      line(ctx,p(...preview.start,0),p(...preview.end,0),'#ffac75',2);
      ctx.setLineDash([]);
      line(ctx,p(...draft.a,0),p(...draft.b,0),'#ffac75',3);
      for (const point of [draft.a,draft.b]) {
        ctx.beginPath();
        ctx.arc(...p(...point,0),4,0,Math.PI*2);
        ctx.fillStyle='#ffdec5'; ctx.fill();
      }
    }
  } else if (cut && !draft) {
    const {start:a,end:b}=cut;
    const corners=[p(...a,0),p(...b,0),p(...b,depth),p(...a,depth)];
    ctx.fillStyle='#ffac7510';
    ctx.beginPath();
    corners.forEach(q=>ctx.lineTo(...q));
    ctx.closePath();
    ctx.fill();
    ctx.setLineDash([5,5]);
    corners.forEach((q,i)=>line(ctx,q,corners[(i+1)%4],'#ffac75ca'));
    ctx.setLineDash([]);
    if (cut.axis===2) {
      ctx.font='bold 12px system-ui';
      ctx.fillStyle='#ffbd91';
      ctx.fillText('A',corners[3][0]+5,corners[3][1]-5);
      ctx.fillText('B',corners[2][0]+5,corners[2][1]-5);
    }
  }
  const ax=w-57, ay=w<430 ? 107 : 59;
  ctx.font='600 11px system-ui';
  ctx.textAlign='center';
  ctx.textBaseline='middle';
  if (h>170 && w>210) {
    [0,1,2].sort((i,j)=>cam.near[i]-cam.near[j]).forEach(i=>{
      const color=['#ff9078','#83dabb','#8dbdff'][i];
      const x=cam.right[i], y=-cam.up[i];
      if (x*x+y*y<.04) return;
      line(ctx,[ax,ay],[ax+28*x,ay+28*y],color,1.7);
      ctx.fillStyle=color;
      ctx.fillText('XYZ'[i],ax+39*x,ay+39*y);
    });
    ctx.beginPath();
    ctx.arc(ax,ay,3,0,2*Math.PI);
    ctx.fillStyle='#e5f4ff'; ctx.fill();
  }
  const length=interval(Math.min(138,w*.39)*spanNm/cam.scale);
  const pixels=length*cam.scale/spanNm, y=h-22, x=23;
  const ink='#d1e1ed';
  ctx.shadowColor='#07121c'; ctx.shadowBlur=4;
  line(ctx,[x,y],[x+pixels,y],ink,1.4);
  for (const t of [0,.5,1]) line(ctx,[x+pixels*t,y-4],[x+pixels*t,y+3],ink,1.3);
  ctx.fillStyle=ink;
  ctx.font='12px system-ui';
  ctx.textAlign='left';
  ctx.fillText(lengthText(length),x,y-14);
  if (w>320 && !draft) {
    ctx.textAlign='right';
    ctx.fillStyle='#a9c1d3';
    ctx.fillText('↻ '+Math.round(yaw*180/Math.PI%360)+'°   ∠ '+Math.round(tilt*180/Math.PI)+'°',w-20,h-23);
  }
}

let profileHit;
function profile(ratio) {
  const ctx=canvas2d('plot',ratio);
  const w=$('plot').clientWidth, h=$('plot').clientHeight;
  const {axis,length}=cut;
  const label=axis===2 ? 'A → B' : 'Δ'+'XY'[1-axis]+'   0';
  const left=22, right=w-22, top=10, base=h-28;
  const x=v=>left+(right-left)*v/(length||1), y=z=>base-(base-top)*z/depth;
  ctx.fillStyle='#a7bfd2';
  ctx.font='11px system-ui';
  for (let i=0; i<=4; i++) {
    const a=left+(right-left)*i/4;
    line(ctx,[a,top],[a,base+3],'#2b4053');
    if (i===0 || i===4 || w>=500) {
      ctx.textAlign=i===0?'left':i===4?'right':'center';
      ctx.fillText(i===0?label:lengthText(length*i/4*spanNm),a,base+17);
    }
  }
  line(ctx,[left,base],[right,base],'#557289');
  for (const l of layers) {
    if (!l.visible) continue;
    ctx.fillStyle=l.swatch.value;
    ctx.globalAlpha=(active && active!==l ? .52 : 1) * l.alpha;
    for (const [a,b] of l.spans) {
      ctx.fillRect(x(a),y(l.z+l.h),Math.max(.75,x(b)-x(a)),Math.max(.75,y(l.z)-y(l.z+l.h)));
    }
  }
  ctx.globalAlpha=1;
  profileHit=(px,py)=>{
    for (let i=layers.length-1; i>=0; --i) {
      const l=layers[i];
      if (!l.visible || py<y(l.z+l.h)-1 || py>y(l.z)+1) continue;
      for (const [a,b] of l.spans) {
        if (px<x(a) || px>x(b)) continue;
        const width=lengthText((b-a)*spanNm);
        const z=number(l.bottom,8)+' … '+number(l.bottom+l.thickness,8)+' nm';
        return {layer:l,text:l.id+' · '+tr('Width')+' '+width+' · Z '+z};
      }
    }
  };
}

function render() {
  needsDraw=false;
  const w=$('stage').clientWidth, h=$('stage').clientHeight;
  if (!w || !h) return;
  const ratio=Math.min(devicePixelRatio || 1,gl?2:1,Math.sqrt(8e6/(w*h)));
  resize($('scene'),w,h,ratio);
  const cam=draft ? camera(w,h,size,depth,0,Math.PI/2,1,[0,0]) : camera(w,h,size,depth,yaw,tilt,zoom,pan);
  projection=cam;
  for (const l of layers) {
    l.opacity=l.alpha*($('translucent').checked ? .48 : 1)*(active && active!==l ? .23 : 1);
  }
  ground(cam,ratio);
  drawMesh(cam,layers,draft ? null : cut);
  overlay(cam,ratio);
  if (cut && !draft) profile(ratio);
}
function download(name,blob) {
  if (!blob) return;
  const link=document.createElement('a');
  link.href=URL.createObjectURL(blob);
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
function saveDocument() {
  download('layouttk-3d.html',new Blob([
    '<!doctype html>\n',beforeModel,source,afterModel
  ],{type:'text/html;charset=utf-8'}));
}
function saveImage() {
  // Read the GPU buffer in the same frame as the draw.
  render();
  const image=document.createElement('canvas'), scene=$('scene');
  const ratio=scene.width/scene.clientWidth;
  image.width=scene.width;
  image.height=scene.height+(cut ? $('plot').height : 0);
  const ctx=image.getContext('2d');
  ctx.fillStyle='#0b141f'; ctx.fillRect(0,0,image.width,image.height);
  for (const id of ['ground','scene','overlay']) ctx.drawImage($(id),0,0);
  if (cut) ctx.drawImage($('plot'),(image.width-$('plot').width)/2,scene.height);
  ctx.scale(ratio,ratio);
  ctx.font='600 13px system-ui'; ctx.fillStyle='#d4e5f4';
  ctx.fillText(model.cell,22,27,scene.clientWidth-122);
  ctx.font='12px system-ui'; ctx.fillStyle='#aac1d4';
  const label=$('heights').textContent+(cut?' · '+$('position').textContent:'');
  ctx.fillText(label,22,47,scene.clientWidth-122);
  image.toBlob(blob=>download('layouttk-3d.png',blob));
}

function rotate(dx,dy) {
  yaw=(yaw+dx*.008)%(2*Math.PI);
  tilt=Math.max(-Math.PI/2,Math.min(Math.PI/2,tilt+dy*.008));
  for (const key of ['orbit','top','front']) pressed($(key),key==='orbit');
  invalidate();
}
function magnify(factor,x,y) {
  const previous=zoom;
  zoom=Math.min(500,Math.max(.12,zoom*factor));
  if (x!==undefined && projection) {
    const q=zoom/previous;
    const ax=projection.width/2, ay=projection.height/2+Math.min(14,projection.height*.04);
    pan=[x-ax-(x-ax-pan[0])*q,y-ay-(y-ay-pan[1])*q];
  } else {
    pan=pan.map(t=>t*zoom/previous);
  }
  invalidate();
}

function gestures(canvas) {
  const pointers=new Map();
  let mode, motion=0, lastHover=0;
  function local(event) {
    const box=canvas.getBoundingClientRect();
    return [event.clientX-box.left,event.clientY-box.top];
  }
  function hover(x,y) {
    if (!projection || performance.now()-lastHover<40) return;
    lastHover=performance.now();
    const hit=hitTest(projection,layers,cut,x,y);
    $('hint').hidden=!hit;
    if (hit) {
      $('hint').textContent=hit.layer.id+' · '+dbuAt(0,hit.p[0])+', '+dbuAt(1,hit.p[1])+' DBU';
      $('hint').style.left=Math.max(4,Math.min(x+14,projection.width-$('hint').offsetWidth-4))+'px';
      $('hint').style.top=Math.max(4,y-34)+'px';
    }
  }
  canvas.oncontextmenu=e=>e.preventDefault();
  canvas.onpointerleave=()=>{ $('hint').hidden=true; };
  canvas.onpointerdown=e=>{
    $('hint').hidden=true;
    if (draft) {
      if (!e.isPrimary || e.button!==0) return;
      canvas.setPointerCapture(e.pointerId);
      draft.a=drawPoint(...local(e));
      draft.b=null;
      return;
    }
    canvas.setPointerCapture(e.pointerId);
    if (!pointers.size) {
      motion=0;
      mode=e.shiftKey || e.button!==0 ? 'pan' : 'orbit';
    } else motion=10;
    pointers.set(e.pointerId,local(e));
  };
  canvas.onpointermove=e=>{
    if (draft) {
      if (draft.a && canvas.hasPointerCapture(e.pointerId)) {
        draft.b=drawPoint(...local(e));
        invalidate();
      }
      return;
    }
    const [x,y]=local(e), last=pointers.get(e.pointerId);
    if (!last) {
      if (e.pointerType==='mouse' && !pointers.size) hover(x,y);
      return;
    }
    const dx=x-last[0], dy=y-last[1];
    pointers.set(e.pointerId,[x,y]);
    motion+=Math.hypot(dx,dy);
    if (pointers.size===2) {
      const [u,v]=[...pointers.values()].find(p=>p!==pointers.get(e.pointerId));
      const old=Math.hypot(u-last[0],v-last[1]);
      if (old>2) magnify(Math.hypot(u-x,v-y)/old,(u+last[0])/2,(v+last[1])/2);
      pan[0]+=dx/2; pan[1]+=dy/2;
      invalidate();
    } else if (mode==='pan') {
      pan[0]+=dx; pan[1]+=dy; invalidate();
    } else if (motion>3) rotate(dx,dy);
  };
  canvas.onpointerup=e=>{
    if (draft?.a && canvas.hasPointerCapture(e.pointerId)) {
      const direction=drawnLine(draft.a,drawPoint(...local(e)));
      if (direction) setCut(2,true,direction);
      return;
    }
    if (!pointers.delete(e.pointerId) || motion>3 || mode==='pan' || !projection) return;
    const l=hitTest(projection,layers,cut,...local(e))?.layer;
    select(l===active ? null : l);
  };
  canvas.onlostpointercapture=canvas.onpointercancel=e=>pointers.delete(e.pointerId);
  canvas.ondblclick=()=>{if (!draft) { select(null); fit(); }};
  canvas.addEventListener('wheel',e=>{
    e.preventDefault();
    if (draft) return;
    $('hint').hidden=true;
    const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?canvas.clientHeight:1);
    magnify(Math.exp(-Math.max(-1,Math.min(1,delta*.0015))),...local(e));
  },{passive:false});
}

function bind() {
  $('language').onchange=e=>{ language=e.target.value; updateLanguage(); };
  $('panel').onclick=()=>panel($('layers').hidden);
  narrow.onchange=()=>{ panel(!narrow.matches); updateStatus(); };
  $('reset').onclick=reset;
  $('load-stack').onclick=()=>$('stack-file').click();
  $('stack-file').onchange=e=>{
    loadStack(e.target.files[0]);
    e.target.value='';
  };
  $('save-stack').onclick=saveStack;
  $('spread').oninput=$('scale').oninput=arrange;
  $('translucent').onchange=$('grid').onchange=invalidate;
  $('bottom').onchange=$('thickness').onchange=changeHeight;
  $('alpha').oninput=()=>{
    setAlpha(active,Number($('alpha').value)/100);
    $('opacity').textContent=$('alpha').value+'%';
    invalidate();
  };
  $('find').oninput=filter;
  $('find').onkeydown=e=>{
    if (e.key==='Enter' && layers.some(l=>!l.row.hidden)) {
      show(l=>!l.row.hidden);
      $('scene').focus();
      if (narrow.matches) panel(false);
    }
  };
  $('show').onclick=()=>show(l=>l.row.hidden ? l.visible : true);
  $('hide').onclick=()=>show(l=>l.row.hidden && l.visible);
  $('empty').onclick=()=>{ $('find').value=''; filter(); show(()=>true); };
  $('isolate').onclick=()=>{ show(l=>l===active); if (narrow.matches) panel(false); };
  $('close').onclick=()=>select(null);
  $('section').onclick=()=>setCut(cut?null:0,true);
  $('x').onclick=()=>setCut(0,true);
  $('y').onclick=()=>setCut(1,true);
  $('oblique').onclick=()=>drawMode(!draft);
  $('cancel-line').onclick=()=>drawMode(false);
  $('slice').oninput=()=>setCut(cut.axis);
  $('position').onclick=editPosition;
  $('coordinate').onblur=()=>finishPosition(true);
  $('coordinate').onkeydown=e=>{
    if (e.key==='Enter' || e.key==='Escape') {
      e.preventDefault();
      finishPosition(e.key==='Enter');
      $('position').focus();
    }
  };
  $('flip').onclick=()=>{cut.sign*=-1; invalidate();};
  $('plot').onpointermove=e=>{
    const hit=profileHit?.(e.offsetX,e.offsetY);
    $('plot').style.cursor=hit ? 'pointer' : '';
    if (hit) $('status').textContent=hit.text;
    else updateStatus();
  };
  $('plot').onpointerleave=updateStatus;
  $('plot').onclick=e=>{
    const hit=profileHit?.(e.offsetX,e.offsetY);
    if (hit) select(hit.layer);
  };
  $('close-section').onclick=()=>setCut(null);
  $('snapshot').onclick=saveImage;
  $('save').onclick=saveDocument;
  for (const id of ['orbit','top','front']) $(id).onclick=()=>view(id);
  $('fit').onclick=fit;
  $('in').onclick=()=>magnify(1.3);
  $('out').onclick=()=>magnify(1/1.3);
  document.addEventListener('keydown',e=>{
    if (e.ctrlKey||e.altKey||e.metaKey || /^(INPUT|SELECT)$/.test(e.target.tagName)) return;
    const key=e.key.toLowerCase();
    if (draft) {
      if (key==='escape') drawMode(false);
      return;
    }
    const buttons={'1':'orbit','2':'top','3':'front',f:'fit',t:'translucent',g:'grid',x:'section',
                   '=':'in','+':'in','-':'out'};
    if (Object.hasOwn(buttons,key)) $(buttons[key]).click();
    else if (key==='escape') {
      if (narrow.matches && !$('layers').hidden) panel(false);
      else if (active) select(null);
      else setCut(null);
    } else if (key.startsWith('arrow')) {
      const dx=(key==='arrowright')-(key==='arrowleft');
      const dy=(key==='arrowdown')-(key==='arrowup');
      if (e.shiftKey) { pan[0]+=dx*30; pan[1]+=dy*30; invalidate(); }
      else rotate(dx*15,dy*15);
    } else return;
    e.preventDefault();
  });
  gestures($('scene'));
  const observer=new ResizeObserver(invalidate);
  observer.observe($('stage'));
  observer.observe($('plot'));
}
function initRenderer() {
  let scene=$('scene');
  const large=layers.reduce((n,l)=>n+2*(l.points.length+l.faces.length),0)>120000;
  gl=scene.getContext('webgl2',{alpha:true,antialias:true,failIfMajorPerformanceCaveat:large});
  if (gl) {
    // Some browsers expose a software GL adapter even with the caveat flag.
    // Its cost on hundreds of thousands of tiny triangles can dominate a frame.
    const info=large && gl.getExtension('WEBGL_debug_renderer_info');
    const software=info && /swiftshader|llvmpipe|softpipe|microsoft basic render/i.test(
      gl.getParameter(info.UNMASKED_RENDERER_WEBGL));
    if (!software) {
      try { drawMesh=gpuRenderer(gl); }
      catch (err) { console.warn('WebGL 2',err); }
    }
  }
  if (gl && drawMesh) {
    scene.addEventListener('webglcontextlost',e=>{
      e.preventDefault();
      $('notice').textContent=tr('Graphics context lost. Reload this file to retry.');
      $('notice').hidden=false;
    });
    scene.addEventListener('webglcontextrestored',()=>{
      drawMesh=gpuRenderer(gl); $('notice').hidden=true; invalidate();
    });
  } else {
    if (gl) {
      // A canvas can have only one context type. Switch before binding input.
      gl.getExtension('WEBGL_lose_context')?.loseContext();
      gl=null;
      const replacement=scene.cloneNode(false);
      scene.replaceWith(replacement);
      scene=replacement;
    }
    drawMesh=cpuRenderer(scene.getContext('2d'));
  }
}
function start() {
  document.title=model.cell+' · layouttk 3D';
  $('cell').textContent=model.cell;
  $('cell').title=model.cell;
  initRenderer();
  panel(!narrow.matches);
  initLayers();
  reset();
  updateLanguage();
  bind();
}
start();
