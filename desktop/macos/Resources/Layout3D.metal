#include <metal_stdlib>
using namespace metal;

// XY is relative to the integer clip origin. Only the view and a small
// per-layer record change while orbiting, cutting or adjusting the stack.
struct Camera {
    float4 right, up, eye, center;
    float4 bounds; // width, height, grid step, unused
    float4 cut;    // keep dot(xy, cut.xy) <= cut.z when cut.w != 0
};
struct Material {
    float4 ink;
    float4 params; // bottom, thickness, primitive, pick ID
};
struct Surface {
    float4 position [[position]];
    float4 point; // world XYZ and relative elevation
    float3 normal [[flat]];
    float section [[flat]];
};

constant float2 corners[6] = {{0,0}, {1,0}, {1,1}, {0,0}, {1,1}, {0,1}};

// The cross-section of each cap triangle is a line segment. Extruding it
// closes the cut even for disconnected regions and clockwise holes.
inline void intersectEdge(float2 a, float2 b, float da, float db,
                          thread float2 &lo, thread float2 &hi) {
    if (da < 0 && db >= 0) lo = mix(a, b, da / (da-db));
    if (da >= 0 && db < 0) hi = mix(a, b, da / (da-db));
}

vertex Surface stackVertex(uint vid [[vertex_id]], uint iid [[instance_id]],
                            device const packed_float2 *xy [[buffer(0)]],
                            constant Camera &c [[buffer(1)]],
                            constant Material &m [[buffer(2)]]) {
    uint kind = uint(m.params.z);
    float2 uv = corners[vid % 6];
    float2 p;
    float h = uv.y;
    float3 n = float3(0, 0, 1);
    float section = 0;
    float2 axis = c.cut.xy;
    float at = c.cut.z;
    bool visible = true;
    if (kind == 4) {
        p = (uv - 0.5) * (c.bounds.xy + 0.24) + 0.5 * c.bounds.xy;
        h = 0;
    } else if (kind == 0) {
        float2 lo = xy[iid*2], hi = xy[iid*2+1];
        if (axis.x > 0) hi.x = min(hi.x, at);
        if (axis.x < 0) lo.x = max(lo.x, -at);
        if (axis.y > 0) hi.y = min(hi.y, at);
        if (axis.y < 0) lo.y = max(lo.y, -at);
        visible = all(hi > lo);
        // Emit only the three camera-facing quads of a box, even on a
        // translucent layer. No index buffer or hidden back faces are needed.
        if (vid < 6) {
            p = mix(lo, hi, uv);
            h = c.eye.z >= 0 ? 1 : 0;
        } else if (vid < 12) {
            p = mix(lo, hi, float2(c.eye.x >= 0 ? 1 : 0, uv.x));
            n = float3(c.eye.x >= 0 ? 1 : -1, 0, 0);
        } else {
            p = mix(lo, hi, float2(uv.x, c.eye.y >= 0 ? 1 : 0));
            n = float3(0, c.eye.y >= 0 ? 1 : -1, 0);
        }
        if (c.cut.w != 0 && dot(n.xy, axis) > 0 && dot(axis, p) == at) section = 1;
    } else if (kind == 1) {
        p = xy[iid*3 + vid];
        h = c.eye.z >= 0 ? 1 : 0;
    } else if (kind == 2) {
        float2 a = xy[iid*2], b = xy[iid*2+1];
        float2 d = b - a;
        n = float3(normalize(float2(d.y, -d.x)), 0);
        // Let the filled triangles close a wall exactly on the cut. A
        // discarded mask touching the plane has no material to close.
        visible = dot(n, c.eye.xyz) > 0 && (dot(a, axis) < at || dot(b, axis) < at);
        p = mix(a, b, uv.x);
    } else {
        float2 a = xy[iid*3], b = xy[iid*3+1], d = xy[iid*3+2];
        float da = dot(a, axis) - at, db = dot(b, axis) - at, dd = dot(d, axis) - at;
        float2 lo = 0, hi = 0;
        intersectEdge(a, b, da, db, lo, hi);
        intersectEdge(b, d, db, dd, lo, hi);
        intersectEdge(d, a, dd, da, lo, hi);
        p = mix(lo, hi, uv.x);
        n = float3(axis, 0);
        section = 1;
    }
    float3 pos = float3(p, m.params.x + h*m.params.y);
    float3 q = pos - c.center.xyz;
    float4 clip = float4(dot(q,c.right.xyz)+c.right.w, dot(q,c.up.xyz)+c.up.w,
                         0.5 - dot(q,c.eye.xyz), 1);
    return {visible ? clip : float4(2,2,2,1), float4(pos,h), n, section};
}

fragment float4 stackFragment(Surface in [[stage_in]], constant Camera &c [[buffer(1)]],
                               constant Material &m [[buffer(2)]]) {
    float2 p = in.point.xy;
    if (m.params.z == 4) {
        float2 grid = p / c.bounds.z;
        float2 line = abs(fract(grid - 0.5) - 0.5) / max(fwidth(grid), 1e-6);
        float2 d = min(p, c.bounds.xy-p);
        float inside = min(d.x,d.y);
        float border = 1 - smoothstep(0., 1.6, abs(inside)/max(fwidth(inside),1e-6));
        float fade = smoothstep(-0.12, 0., inside);
        float g = (1-smoothstep(0.,1.,min(line.x,line.y))) * fade;
        float marker = c.cut.w * (1-smoothstep(0., 2., abs(dot(c.cut.xy,p)-c.cut.z)
                                      / max(fwidth(dot(c.cut.xy,p)),1e-6)));
        float3 rgb = float3(.043,.073,.112) + float3(.025,.04,.058)*fade
                     + float3(.065,.095,.124)*g + float3(.10,.18,.22)*border;
        return float4(mix(rgb, float3(.98,.78,.43), marker*fade), 1);
    }
    if (in.section == 0 && dot(c.cut.xy, p) > c.cut.z) discard_fragment();
    if (m.params.w > 0) {
        uint id = uint(m.params.w);
        return float4(float(id & 255)/255, float(id >> 8)/255, 0, 1);
    }
    float h = in.point.w;
    float side = .46 + .16*in.normal.x - .12*in.normal.y + .17*h;
    side += .16*smoothstep(1-clamp(fwidth(h), .00001, .25), 1., h);
    float sheen = .5 + .5*cos(5.*p.x - 3.*p.y + in.point.z);
    float3 top = m.ink.rgb*(.91 + .08*sheen) + float3(.035,.05,.06)*sheen;
    float3 rgb = mix(m.ink.rgb*side, top, in.normal.z);
    if (in.section > 0) rgb = mix(m.ink.rgb, float3(1,.91,.74), .27);
    return float4(rgb, m.ink.a);
}
