// Orthographic projection shared by the mesh, cut caps, grid and pointer ray.
// World units are the longest XY span. The original i64 origin stays in Rust
// and in the data block as decimal strings, never in a GPU float.
function camera(width, height, size, depth, yaw, tilt, zoom, pan) {
  const a = Math.sin(yaw), b = Math.cos(yaw);
  const s = Math.sin(tilt), c = Math.cos(tilt);
  const right = [b, a, 0], up = [-a*s, b*s, c], near = [a*c, -b*c, s];
  const center = [size[0]/2, size[1]/2, depth/2];
  const w = Math.abs(b)*size[0] + Math.abs(a)*size[1];
  const h = Math.abs(a*s)*size[0] + Math.abs(b*s)*size[1] + c*depth;
  const scale = zoom * Math.min(width*0.86 / Math.max(w, .001),
    Math.max(1, height - 80)*.88 / Math.max(h, .001));
  const ox = width/2 + pan[0], oy = height/2 + pan[1] + Math.min(14, height*.04);
  function project(x, y, z) {
    x -= center[0]; y -= center[1]; z -= center[2];
    return [ox + (x*b + y*a)*scale, oy - (up[0]*x + up[1]*y + c*z)*scale];
  }
  return {width, height, scale, center, right, up, near, ox, oy, project, depth};
}

function edges(layer, visit) {
  let start = 0;
  for (const end of layer.ends) {
    for (let i = start; i < end; ++i) visit(i, i+1 < end ? i+1 : start);
    start = end;
  }
}

// Use the same unit normal and along-line coordinate for rendering, picking,
// and the profile. Extend a drawn line to the edges of the exported window.
function dot2(a,b) { return a[0]*b[0] + a[1]*b[1]; }
function sectionLine(size, normal, along, at) {
  const origin = normal.map(v=>v*at);
  let low=-Infinity, high=Infinity;
  for (let i=0; i<2; ++i) {
    if (!along[i]) continue;
    const a=-origin[i]/along[i], b=(size[i]-origin[i])/along[i];
    low=Math.max(low,Math.min(a,b));
    high=Math.min(high,Math.max(a,b));
  }
  const start=origin.map((v,i)=>v+low*along[i]);
  const length=Math.max(0,high-low);
  const point=t=>[start[0]+t*along[0],start[1]+t*along[1]];
  return {normal,along,at,point,length,start,end:point(length)};
}

// A half-open rule counts a vertex once at a crossing, twice or never at
// a tangency. Intersect the actual union boundaries, including inner walls.
function sectionSpans(layer, {normal, along, at, start, length}) {
  const hits = [], first=dot2(start,along);
  const distance=p=>{
    const v=dot2(p,normal)-at;
    return Math.abs(v)<8*Number.EPSILON ? 0 : v;
  };
  edges(layer, (i, j) => {
    const a = layer.points[i], b = layer.points[j];
    const da=distance(a), db=distance(b);
    if ((da > 0) === (db > 0)) return;
    const t=da/(da-db);
    const offset=(1-t)*dot2(a,along)+t*dot2(b,along)-first;
    hits.push(Math.max(0,Math.min(length,offset)));
  });
  hits.sort((a, b) => a-b);
  const spans = [];
  for (let i = 1; i < hits.length; i += 2) {
    if (hits[i-1] < hits[i]) spans.push([hits[i-1], hits[i]]);
  }
  return spans;
}

// Use the same closed solids for both renderers. Z values here are unit
// heights. Moving or stretching a layer only changes its transform.
function geometry(layer) {
  const n = layer.points.length;
  const xyz = new Float32Array(6*n);
  layer.points.forEach(([x, y], i) => xyz.set([x,y,0, x,y,1], 6*i));
  const triangles = new Uint32Array(6*(n + layer.faces.length));
  let k = 0;
  for (const [a,b,c] of layer.faces) {
    triangles.set([2*a+1,2*b+1,2*c+1, 2*c,2*b,2*a], k);
    k += 6;
  }
  edges(layer, (i,j) => {
    const a = 2*i, b = 2*j;
    triangles.set([a,b,b+1, a,b+1,a+1], k);
    k += 6;
  });
  return {xyz, triangles};
}

function cutGeometry(layer, cut) {
  const xyz = new Float32Array(layer.spans.length*12);
  const triangles = new Uint32Array(layer.spans.length*6);
  layer.spans.forEach(([a,b], i) => {
    const [x,y]=cut.point(a), [u,v]=cut.point(b);
    xyz.set([x,y,0, u,v,0, u,v,1, x,y,1], i*12);
    const k = 4*i;
    triangles.set([k,k+1,k+2,k,k+2,k+3], i*6);
  });
  return {xyz, triangles};
}

// Draw opaque layers first. For translucent layers composite only their
// nearest surface per pixel, in elevation order, to avoid internal seams.
function renderOrder(layers, cam) {
  const visible = layers.filter(l => l.visible);
  const ordered = visible.sort((a,b) => (a.z+a.h/2 - b.z-b.h/2) * Math.sign(cam.near[2] || 1));
  return ordered.filter(l => l.opacity === 1).concat(ordered.filter(l => l.opacity !== 1));
}

function gpuRenderer(gl) {
  const program = gl.createProgram();
  function shader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
    gl.deleteShader(s);
  }
  shader(gl.VERTEX_SHADER, `#version 300 es
    layout(location=0) in vec3 position;
    uniform vec3 right, up, nearAxis, center;
    uniform vec2 offset, height;
    out vec3 point;
    out float fraction;
    void main() {
      fraction = position.z;
      point = vec3(position.xy, height.x + fraction*height.y);
      vec3 q = point-center;
      gl_Position = vec4(dot(q,right)+offset.x, dot(q,up)+offset.y, -dot(q,nearAxis), 1.);
    }`);
  shader(gl.FRAGMENT_SHADER, `#version 300 es
    precision highp float;
    in vec3 point;
    in float fraction;
    uniform vec4 paint;
    uniform vec3 cut;
    uniform bool section;
    out vec4 frag;
    void main() {
      vec3 n = normalize(cross(dFdx(point),dFdy(point)));
      if (!section && dot(vec3(point.xy,1.),cut) < 0.) discard;
      float face = abs(n.z);
      float side = .43 + .18*n.x - .12*n.y + .19*fraction;
      side += .19*smoothstep(1. - clamp(fwidth(fraction), .00001, .25), 1., fraction);
      float sheen = .5 + .5*cos(5.*point.x - 3.*point.y + point.z);
      vec3 surface = paint.rgb*(.91 + .08*sheen) + vec3(.035,.05,.06)*sheen;
      vec3 ink = mix(paint.rgb*side, surface, face);
      if (section) ink = mix(paint.rgb, vec3(1.,.91,.74), .27);
      frag = vec4(ink*paint.a, paint.a);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const u = {};
  for (const name of ['right','up','nearAxis','center','offset','height','paint','cut','section']) {
    u[name] = gl.getUniformLocation(program, name);
  }
  gl.enable(gl.DEPTH_TEST);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.enableVertexAttribArray(0);
  const cache = new WeakMap();
  const caps = {vertices: gl.createBuffer(), indices: gl.createBuffer()};
  function upload(mesh, buffers, usage) {
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers.vertices);
    gl.bufferData(gl.ARRAY_BUFFER, mesh.xyz, usage);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers.indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.triangles, usage);
    buffers.count = mesh.triangles.length;
  }
  function draw(buffers, section) {
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers.vertices);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers.indices);
    gl.uniform1i(u.section, section);
    gl.drawElements(gl.TRIANGLES, buffers.count, gl.UNSIGNED_INT, 0);
  }
  return (cam, layers, cut) => {
    gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const {width, height, scale, center, right, up, near, ox, oy} = cam;
    gl.uniform3fv(u.right, right.map(v => v*2*scale/width));
    gl.uniform3fv(u.up, up.map(v => v*2*scale/height));
    gl.uniform3fv(u.nearAxis, near.map(v => v/Math.max(1, cam.depth)));
    gl.uniform3fv(u.center, center);
    gl.uniform2f(u.offset, 2*ox/width-1, 1-2*oy/height);
    if (cut) gl.uniform3f(u.cut, cut.normal[0]*cut.sign, cut.normal[1]*cut.sign, -cut.sign*cut.at);
    else gl.uniform3f(u.cut, 0, 0, 1);
    for (const layer of renderOrder(layers, cam)) {
      let buffers = cache.get(layer);
      if (!buffers) {
        buffers = {vertices: gl.createBuffer(), indices: gl.createBuffer()};
        upload(geometry(layer), buffers, gl.STATIC_DRAW);
        cache.set(layer, buffers);
      }
      const sliced = cut && layer.spans.length;
      if (sliced) upload(cutGeometry(layer, cut), caps, gl.STREAM_DRAW);
      gl.uniform2f(u.height, layer.z, layer.h);
      gl.uniform4f(u.paint, ...layer.rgb, layer.opacity);
      function surfaces() {
        draw(buffers, false);
        if (sliced) draw(caps, true);
      }
      if (layer.opacity === 1) {
        surfaces();
      } else {
        gl.colorMask(false,false,false,false);
        surfaces();
        gl.colorMask(true,true,true,true);
        gl.depthFunc(gl.EQUAL);
        gl.enable(gl.BLEND);
        surfaces();
        gl.disable(gl.BLEND);
        gl.depthFunc(gl.LESS);
      }
    }
  };
}

// Software depth buffer for browsers without WebGL. Rasterize the same
// triangles, including the vertical cut faces. Keep only one visible surface
// of each layer before compositing it over the preceding layers.
function cpuRenderer(ctx) {
  const cache = new WeakMap();
  let image, depth, colors, touched;
  return (cam, layers, cut) => {
    const {width:w, height:h} = ctx.canvas;
    if (!image || image.width !== w || image.height !== h) {
      image = ctx.createImageData(w,h);
      depth = new Float32Array(w*h);
      colors = new Uint8ClampedArray(3*w*h);
      touched = new Int32Array(w*h);
    }
    image.data.fill(0);
    depth.fill(-Infinity);
    let count = 0;
    function raster(layer, {xyz, triangles}, section) {
      const v = new Float32Array(xyz.length/3*4);
      for (let i=0, k=0; i<xyz.length; i+=3, k+=4) {
        const x=xyz[i], y=xyz[i+1], z=layer.z+layer.h*xyz[i+2];
        const p=cam.project(x,y,z);
        v[k] = p[0]*w/cam.width; v[k+1] = p[1]*h/cam.height;
        v[k+2] = x*cam.near[0]+y*cam.near[1]+z*cam.near[2];
        v[k+3] = !section && cut ? (x*cut.normal[0]+y*cut.normal[1]-cut.at)*cut.sign : 1;
      }
      for (let i=0; i<triangles.length; i+=3) {
        const a=4*triangles[i], b=4*triangles[i+1], c=4*triangles[i+2];
        const ax=v[a], ay=v[a+1], bx=v[b], by=v[b+1], cx=v[c], cy=v[c+1];
        const det=(bx-ax)*(cy-ay)-(cx-ax)*(by-ay);
        if (!det || (!section && det>0)) continue;
        const x0=Math.max(0,Math.floor(Math.min(ax,bx,cx))), x1=Math.min(w,Math.ceil(Math.max(ax,bx,cx)));
        const y0=Math.max(0,Math.floor(Math.min(ay,by,cy))), y1=Math.min(h,Math.ceil(Math.max(ay,by,cy)));
        const wall = i - layer.faces.length*6;
        const edge = i - i%6;
        const light = section ? 1.12 : wall < 0 ? 1 :
          .57 + .14*Math.sign(xyz[3*triangles[edge+1]+1]-xyz[3*triangles[edge]+1]);
        for (let y=y0; y<y1; ++y) for (let x=x0; x<x1; ++x) {
          const dx=x+.5-ax, dy=y+.5-ay;
          const u=(dx*(cy-ay)-dy*(cx-ax))/det, t=(dy*(bx-ax)-dx*(by-ay))/det;
          const s=1-u-t;
          if (s<0 || t<0 || u<0 || s*v[a+3]+u*v[b+3]+t*v[c+3]<0) continue;
          const z=s*v[a+2]+u*v[b+2]+t*v[c+2], index=y*w+x;
          if (z <= depth[index]) continue;
          if (colors[3*index] === 0) touched[count++]=index;
          depth[index] = z;
          for (let channel=0; channel<3; ++channel)
            colors[3*index+channel]=Math.max(1,layer.rgb[channel]*255*light);
        }
      }
    }
    for (const layer of renderOrder(layers,cam)) {
      if (!cache.has(layer)) cache.set(layer,geometry(layer));
      raster(layer, cache.get(layer), false);
      if (cut) raster(layer,cutGeometry(layer,cut),true);
      const alpha=layer.opacity, pixels=image.data;
      while (count) {
        const i=touched[--count];
        const back=(1-alpha)*pixels[4*i+3]/255;
        for (let j=0;j<3;++j)
          pixels[4*i+j]=(colors[3*i+j]*alpha+pixels[4*i+j]*back)/(alpha+back);
        pixels[4*i+3]=255*(alpha+back);
        colors[3*i]=0;
      }
    }
    ctx.putImageData(image,0,0);
  };
}

// Intersect an orthographic pointer ray with the cap, boundary walls and
// section faces. This keeps layer picking independent of the GPU backend.
function hitTest(cam, layers, cut, x, y) {
  const u=(x-cam.ox)/cam.scale, v=(cam.oy-y)/cam.scale;
  const o=cam.center.map((a,i) => a+cam.right[i]*u+cam.up[i]*v), d=cam.near;
  let best=null, depth=-Infinity;
  for (const layer of layers) {
    if (!layer.visible) continue;
    const accept = t => {
      if (t <= depth || !Number.isFinite(t)) return;
      const p=o.map((a,i) => a+t*d[i]);
      if (cut && (dot2(p,cut.normal)-cut.at)*cut.sign < -1e-9) return;
      if (p[2] >= layer.z-1e-9 && p[2] <= layer.z+layer.h+1e-9) {
        depth=t;
        best={layer,p};
      }
    };
    const cap=(layer.z + (d[2]>0 ? layer.h : 0) - o[2])/d[2];
    const px=o[0]+d[0]*cap, py=o[1]+d[1]*cap;
    let inside=false;
    edges(layer, (i,j) => {
      const a=layer.points[i], b=layer.points[j];
      const dx=b[0]-a[0], dy=b[1]-a[1];
      if ((a[1]>py)!==(b[1]>py) && px<a[0]+dx*(py-a[1])/dy) inside=!inside;
      const det=d[0]*dy-d[1]*dx;
      if (Math.abs(det)<1e-15) return;
      const rx=a[0]-o[0], ry=a[1]-o[1];
      const fraction=(rx*d[1]-ry*d[0])/det;
      if (fraction>=0 && fraction<=1) accept((rx*dy-ry*dx)/det);
    });
    if (inside) accept(cap);
    if (cut && dot2(d,cut.normal)) {
      const t=(cut.at-dot2(o,cut.normal))/dot2(d,cut.normal);
      const q=dot2(o,cut.along)+t*dot2(d,cut.along)-dot2(cut.start,cut.along);
      if (layer.spans.some(([a,b]) => a<=q && q<=b)) accept(t);
    }
  }
  return best;
}
