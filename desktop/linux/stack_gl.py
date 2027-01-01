"""Instanced OpenGL 3.3 renderer for a Gtk.GLArea. No per-frame mesh copies."""

import ctypes as ct
import math
import sys

# All material and camera parameters are uniforms. The vertex shader expands
# rectangles, triangles and directed edges directly from the engine's buffer.
VERTEX = b"""#version 330 core
layout(location=0) in vec4 ab;
layout(location=1) in vec2 third;
uniform vec4 rightAxis, upAxis, eye, center, bounds, cut, params;
out vec4 point;
flat out vec3 normal;
flat out int section;
const vec2 corner[6] = vec2[6](vec2(0,0),vec2(1,0),vec2(1,1),vec2(0,0),vec2(1,1),vec2(0,1));
void intersectEdge(vec2 a, vec2 b, float da, float db, inout vec2 lo, inout vec2 hi) {
    if (da < 0 && db >= 0) lo = mix(a, b, da / (da-db));
    if (da >= 0 && db < 0) hi = mix(a, b, da / (da-db));
}
void main() {
    vec2 uv = corner[gl_VertexID % 6], p;
    float h = uv.y;
    int kind = int(params.z);
    normal = vec3(0,0,1);
    section = 0;
    bool visible = true;
    vec2 axis = cut.xy;
    float at = cut.z;
    if (kind == 4) {
        p = (uv-.5) * (bounds.xy+.24) + .5*bounds.xy;
        h = 0;
    } else if (kind == 0) {
        vec2 lo = ab.xy, hi = ab.zw;
        if (axis.x > 0) hi.x = min(hi.x, at);
        if (axis.x < 0) lo.x = max(lo.x, -at);
        if (axis.y > 0) hi.y = min(hi.y, at);
        if (axis.y < 0) lo.y = max(lo.y, -at);
        visible = all(greaterThan(hi, lo));
        if (gl_VertexID < 6) {
            p = mix(lo, hi, uv);
            h = eye.z >= 0 ? 1 : 0;
        } else if (gl_VertexID < 12) {
            p = mix(lo, hi, vec2(eye.x >= 0 ? 1 : 0,uv.x));
            normal = vec3(eye.x >= 0 ? 1 : -1,0,0);
        } else {
            p = mix(lo, hi, vec2(uv.x, eye.y >= 0 ? 1 : 0));
            normal = vec3(0,eye.y >= 0 ? 1 : -1,0);
        }
        if (cut.w != 0 && dot(normal.xy,axis)>0 && dot(axis,p)==at) section = 1;
    } else if (kind == 1) {
        p = gl_VertexID == 0 ? ab.xy : gl_VertexID == 1 ? ab.zw : third;
        h = eye.z >= 0 ? 1 : 0;
    } else if (kind == 2) {
        vec2 d = ab.zw - ab.xy;
        normal = vec3(normalize(vec2(d.y,-d.x)),0);
        // A wall on the plane belongs to the section. With no retained
        // triangle behind it there should be no wall at all.
        visible = dot(normal, eye.xyz) > 0 &&
                  (dot(axis,ab.xy) < at || dot(axis,ab.zw) < at);
        p = mix(ab.xy,ab.zw,uv.x);
    } else {
        vec2 a = ab.xy, b = ab.zw, d = third;
        float da = dot(a,axis)-at, db = dot(b,axis)-at, dd = dot(d,axis)-at;
        vec2 lo = vec2(0), hi = vec2(0);
        intersectEdge(a,b,da,db,lo,hi);
        intersectEdge(b,d,db,dd,lo,hi);
        intersectEdge(d,a,dd,da,lo,hi);
        p = mix(lo,hi,uv.x);
        normal = vec3(axis,0);
        section = 1;
    }
    vec3 pos = vec3(p, params.x + h*params.y);
    vec3 q = pos - center.xyz;
    point = vec4(pos,h);
    gl_Position = visible ? vec4(dot(q,rightAxis.xyz)+rightAxis.w, dot(q,upAxis.xyz)+upAxis.w,
                                  -dot(q,eye.xyz), 1) : vec4(2,2,2,1);
}
"""

FRAGMENT = b"""#version 330 core
in vec4 point;
flat in vec3 normal;
flat in int section;
uniform vec4 ink, bounds, cut, params;
out vec4 frag;
void main() {
    vec2 p = point.xy;
    if (params.z == 4) {
        vec2 grid = p/bounds.z;
        vec2 line = abs(fract(grid-.5)-.5) / max(fwidth(grid),1e-6);
        vec2 d = min(p,bounds.xy-p);
        float inside = min(d.x,d.y);
        float border = 1 - smoothstep(0.,1.6,abs(inside)/max(fwidth(inside),1e-6));
        float fade = smoothstep(-.12,0.,inside);
        float g = (1-smoothstep(0.,1.,min(line.x,line.y)))*fade;
        float mark = cut.w*(1-smoothstep(0.,2.,abs(dot(cut.xy,p)-cut.z)/max(fwidth(dot(cut.xy,p)),1e-6)));
        vec3 rgb = vec3(.043,.073,.112) + vec3(.025,.04,.058)*fade
                   + vec3(.065,.095,.124)*g + vec3(.10,.18,.22)*border;
        frag = vec4(mix(rgb,vec3(.98,.78,.43),mark*fade),1);
        return;
    }
    if (section == 0 && dot(cut.xy,p) > cut.z) discard;
    if (params.w > 0) {
        int id = int(params.w);
        frag = vec4(float(id & 255)/255., float(id >> 8)/255.,0,1);
        return;
    }
    float h = point.w;
    float side = .46 + .16*normal.x - .12*normal.y + .17*h;
    side += .16*smoothstep(1.-clamp(fwidth(h),.00001,.25),1.,h);
    float sheen = .5+.5*cos(5.*p.x-3.*p.y+point.z);
    vec3 top = ink.rgb*(.91+.08*sheen) + vec3(.035,.05,.06)*sheen;
    vec3 rgb = mix(ink.rgb*side,top,normal.z);
    if (section != 0) rgb = mix(ink.rgb,vec3(1,.91,.74),.27);
    frag = vec4(rgb,ink.a);
}
"""


class GL:
    """Use GTK's existing libepoxy dispatch table for the current GL context."""

    def __init__(self):
        if sys.platform == "darwin":
            self.lib = ct.CDLL("libepoxy.0.dylib")
        else:
            self.lib = ct.CDLL("libepoxy.so.0")
        i, p, f, s = ct.c_int, ct.c_void_p, ct.c_float, ct.c_char_p

        def bind(names, result=None, *args):
            for name in names.split():
                proc = ct.CFUNCTYPE(result, *args).in_dll(self.lib, "epoxy_gl" + name)
                setattr(self, name, proc)

        bind("GetString", s, i)
        bind("GetError CreateProgram", i)
        bind("CreateShader", i, i)
        bind("ShaderSource", None, i, i, p, p)
        bind("CompileShader LinkProgram UseProgram DeleteProgram DeleteShader", None, i)
        bind("GetShaderiv GetProgramiv", None, i, i, p)
        bind("GetShaderInfoLog GetProgramInfoLog", None, i, i, p, p)
        bind("AttachShader BindBuffer VertexAttribDivisor", None, i, i)
        bind("GenBuffers GenVertexArrays DeleteBuffers DeleteVertexArrays", None, i, p)
        bind("BindVertexArray EnableVertexAttribArray DisableVertexAttribArray", None, i)
        bind("BufferData", None, i, ct.c_ssize_t, p, i)
        bind("VertexAttribPointer", None, i, i, i, ct.c_ubyte, i, p)
        bind("GetUniformLocation", i, i, s)
        bind("Uniform4f", None, i, f, f, f, f)
        bind("DrawArraysInstanced Viewport Scissor BlendFuncSeparate", None, i, i, i, i)
        bind("ClearColor", None, f, f, f, f)
        bind("Clear Enable Disable DepthFunc", None, i)
        bind("ReadPixels", None, i, i, i, i, i, i, p)

    def link(self):
        program = self.CreateProgram()
        status = ct.c_int()
        log = ct.create_string_buffer(2048)
        try:
            for kind, source in ((0x8B31, VERTEX), (0x8B30, FRAGMENT)):
                shader = self.CreateShader(kind)
                self.ShaderSource(shader, 1, ct.byref(ct.c_char_p(source)), None)
                self.CompileShader(shader)
                self.GetShaderiv(shader, 0x8B81, ct.byref(status))
                if not status.value:
                    self.GetShaderInfoLog(shader, len(log), None, log)
                    self.DeleteShader(shader)
                    raise RuntimeError(log.value.decode("utf8", "replace"))
                self.AttachShader(program, shader)
                self.DeleteShader(shader)
            self.LinkProgram(program)
            self.GetProgramiv(program, 0x8B82, ct.byref(status))
            if not status.value:
                self.GetProgramInfoLog(program, len(log), None, log)
                raise RuntimeError(log.value.decode("utf8", "replace"))
            return program
        except RuntimeError:
            self.DeleteProgram(program)
            raise


class Renderer:
    def __init__(self, data):
        gl = self.gl = GL()
        self.name = gl.GetString(0x1F01).decode("utf-8", "replace")
        self.program = gl.link()
        self.locations = {k: gl.GetUniformLocation(self.program, k.encode("ascii"))
                          for k in ("ink", "params", "cut", "rightAxis", "upAxis", "bounds", "center", "eye")}
        self.vao, self.buffer = ct.c_uint(), ct.c_uint()
        gl.GenVertexArrays(1, ct.byref(self.vao))
        gl.GenBuffers(1, ct.byref(self.buffer))
        gl.BindVertexArray(self.vao.value)
        gl.BindBuffer(0x8892, self.buffer.value)
        gl.BufferData(0x8892, len(data), ct.c_char_p(data), 0x88E4)  # GL_STATIC_DRAW
        gl.VertexAttribDivisor(0, 1)
        gl.VertexAttribDivisor(1, 1)
        gl.BindVertexArray(0)
        gl.BindBuffer(0x8892, 0)
        if gl.GetError():
            self.close()
            raise RuntimeError("OpenGL buffer upload failed")

    def close(self):
        self.gl.DeleteBuffers(1, ct.byref(self.buffer))
        self.gl.DeleteVertexArrays(1, ct.byref(self.vao))
        self.gl.DeleteProgram(self.program)

    def draw(self, state, width, height, ratio, pick=None):
        gl, loc = self.gl, self.locations
        gl.Viewport(0, 0, width*ratio, height*ratio)
        if pick:
            px, py = int(pick[0]*ratio), height*ratio-1-int(pick[1]*ratio)
            if px < 0 or px >= width*ratio or py < 0 or py >= height*ratio:
                return -1
            # Restrict the ID clear and rasterization to the requested pixel.
            gl.Enable(0x0C11)  # GL_SCISSOR_TEST
            gl.Scissor(px, py, 1, 1)
        else:
            gl.Disable(0x0C11)
        gl.Disable(0x8DB9)  # GL_FRAMEBUFFER_SRGB, input colors are already sRGB
        gl.Disable(0x0B44)  # GL_CULL_FACE, the shader emits camera-facing faces
        gl.Disable(0x0BD0)  # GL_DITHER, preserve exact pick values
        gl.ClearColor(*(0, 0, 0, 1) if pick else (.043, .073, .112, 1))
        gl.Clear(0x4000 | 0x0100)
        gl.BindVertexArray(self.vao.value)
        gl.BindBuffer(0x8892, self.buffer.value)
        gl.UseProgram(self.program)
        a, b = math.sin(state.yaw), math.cos(state.yaw)
        s, c = math.sin(state.tilt), math.cos(state.tilt)
        x, y = state.size
        wide = abs(b)*x + abs(a)*y
        tall = abs(a*s)*x + abs(b*s)*y + c*state.depth
        scale = state.zoom * min(width*.86/max(.001, wide), height*.82/max(.001, tall))
        sx, sy, sz = 2*scale/width, 2*scale/height, 1.14/max(1, state.depth)
        gl.Uniform4f(loc["rightAxis"], b*sx, a*sx, 0, 2*state.dx/width)
        gl.Uniform4f(loc["upAxis"], -a*s*sy, b*s*sy, c*sy, -2*state.dy/height)
        gl.Uniform4f(loc["eye"], a*c*sz, -b*c*sz, s*sz, 0)
        gl.Uniform4f(loc["center"], x/2, y/2, state.depth/2, 0)
        interval = max(1, 45*state.span/scale)
        base = 10**math.floor(math.log10(interval))
        step = base * (1 if interval/base < 2 else 2 if interval/base < 5 else 5)
        gl.Uniform4f(loc["bounds"], x, y, step/state.span, 0)
        nx, ny, at, enabled = state.cut()
        gl.Uniform4f(loc["cut"], nx, ny, at, enabled)
        gl.Disable(0x0B71)
        gl.Disable(0x0BE2)
        if state.grid and not pick:
            gl.DisableVertexAttribArray(0)
            gl.DisableVertexAttribArray(1)
            gl.Uniform4f(loc["params"], -.015, 0, 4, 0)
            gl.DrawArraysInstanced(4, 0, 6, 1)
        gl.Enable(0x0B71)  # GL_DEPTH_TEST
        gl.DepthFunc(0x0203)
        gl.EnableVertexAttribArray(0)
        for transparent, batches in ((False, state.opaque), (True, state.transparent)):
            if transparent and not pick:
                gl.Enable(0x0BE2)
                gl.BlendFuncSeparate(0x0302, 0x0303, 1, 0x0303)
            for layer, z, h, opacity in (batches if (s >= 0) == transparent else reversed(batches)):
                offset = layer["offset"]
                code = layer["index"] + 1 if pick else 0
                gl.Uniform4f(loc["ink"], *layer["rgb"], opacity)
                if layer["boxes"]:
                    gl.VertexAttribPointer(0, 4, 0x1406, 0, 16, offset)
                    gl.Uniform4f(loc["params"], z, h, 0, code)
                    gl.DrawArraysInstanced(4, 0, 18, layer["boxes"])
                else:
                    gl.VertexAttribPointer(0, 4, 0x1406, 0, 24, offset)
                    gl.EnableVertexAttribArray(1)
                    gl.VertexAttribPointer(1, 2, 0x1406, 0, 24, offset + 16)
                    gl.Uniform4f(loc["params"], z, h, 1, code)
                    gl.DrawArraysInstanced(4, 0, 3, layer["caps"])
                    if enabled and nx*a*c-ny*b*c > 0:
                        gl.Uniform4f(loc["params"], z, h, 3, code)
                        gl.DrawArraysInstanced(4, 0, 6, layer["caps"])
                    gl.DisableVertexAttribArray(1)
                    gl.VertexAttribPointer(0, 4, 0x1406, 0, 16, offset + 24*layer["caps"])
                    gl.Uniform4f(loc["params"], z, h, 2, code)
                    gl.DrawArraysInstanced(4, 0, 6, layer["edges"])
        gl.BindVertexArray(0)
        gl.BindBuffer(0x8892, 0)
        gl.UseProgram(0)
        gl.Disable(0x0BE2)
        gl.Disable(0x0B71)
        if pick:
            gl.Disable(0x0C11)
            pixel = (ct.c_ubyte * 4)()
            gl.ReadPixels(px, py, 1, 1, 0x1908, 0x1401, pixel)
            return pixel[0] + 256*pixel[1] - 1
