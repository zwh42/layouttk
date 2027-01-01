using System.Numerics;
using System.Runtime.InteropServices;

namespace Layouttk;

// The worker sends XY once. Build a unit-height solid in a background task.
// The renderer keeps those vertices when a layer moves, scales or disappears.
internal interface IStackSurface
{
    void Cap(Vector2 a, Vector2 b, Vector2 c, Vector2? d = null);
    void Wall(Vector2 a, Vector2 b);
}

internal readonly record struct StackCut(int Axis, float Position, bool Flip)
{
    private float Distance(Vector2 p) => ((Axis == 1 ? p.X : p.Y) - Position) * (Flip ? -1 : 1);

    private Vector2 Crossing(Vector2 a, Vector2 b, float da, float db)
    {
        if (da == 0) return a;
        if (db == 0) return b;
        var p = a + (b - a) * (da / (da - db));
        if (Axis == 1) p.X = Position; else p.Y = Position;
        return p;
    }

    public void Emit(MeshLayer layer, ReadOnlySpan<byte> data, IStackSurface surface, CancellationToken token)
    {
        var xy = MemoryMarshal.Cast<byte, Vector2>(data);
        for (int i = 0; i < layer.Boxes; ++i)
        {
            if ((i & 1023) == 0) token.ThrowIfCancellationRequested();
            var lo = xy[2 * i];
            var hi = xy[2 * i + 1];
            if (Axis == 1)
            {
                if (Flip) lo.X = Math.Max(lo.X, Position); else hi.X = Math.Min(hi.X, Position);
            }
            if (Axis == 2)
            {
                if (Flip) lo.Y = Math.Max(lo.Y, Position); else hi.Y = Math.Min(hi.Y, Position);
            }
            if (lo.X >= hi.X || lo.Y >= hi.Y) continue;
            var b = new Vector2(hi.X, lo.Y);
            var d = new Vector2(lo.X, hi.Y);
            surface.Cap(lo, b, hi, d);
            surface.Wall(lo, b);
            surface.Wall(b, hi);
            surface.Wall(hi, d);
            surface.Wall(d, lo);
        }
        xy = xy[(2 * layer.Boxes)..];
        for (int i = 0; i < layer.Caps; ++i)
        {
            if ((i & 1023) == 0) token.ThrowIfCancellationRequested();
            var triangle = xy.Slice(3 * i, 3);
            if (Axis == 0) surface.Cap(triangle[0], triangle[1], triangle[2]);
            else ClipCap(triangle, surface);
        }
        xy = xy[(3 * layer.Caps)..];
        for (int i = 0; i < layer.Edges; ++i)
        {
            if ((i & 1023) == 0) token.ThrowIfCancellationRequested();
            var a = xy[2 * i];
            var b = xy[2 * i + 1];
            if (Axis != 0)
            {
                float da = Distance(a), db = Distance(b);
                if (da >= 0 && db >= 0) continue;
                if (da > 0) a = Crossing(a, b, da, db);
                if (db > 0) b = Crossing(a, b, da, db);
            }
            if (a != b) surface.Wall(a, b);
        }
    }

    // Close the section from intersections with the filled cap triangles.
    // Using only the mask's bounding box here would incorrectly fill holes.
    private void ClipCap(ReadOnlySpan<Vector2> triangle, IStackSurface surface)
    {
        Span<Vector2> polygon = stackalloc Vector2[4];
        int n = 0;
        Vector2 leave = default, enter = default;
        var prev = triangle[2];
        float before = Distance(prev);
        foreach (var p in triangle)
        {
            float after = Distance(p);
            if ((before < 0) != (after < 0))
            {
                var crossing = Crossing(prev, p, before, after);
                polygon[n++] = crossing;
                if (before < 0) leave = crossing; else enter = crossing;
            }
            if (after < 0) polygon[n++] = p;
            prev = p;
            before = after;
        }
        for (int i = 2; i < n; ++i)
            if (polygon[0] != polygon[i-1] && polygon[i] != polygon[i-1] && polygon[0] != polygon[i])
                surface.Cap(polygon[0], polygon[i-1], polygon[i]);
        if (leave != enter) surface.Wall(leave, enter);
    }
}
