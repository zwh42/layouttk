using System.Windows;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    // Keep a private snapshot of the stored polygon or path centerline. The preview
    // and final request both use this snapshot, even if a new preview frame arrives.
    private sealed record HandleSet(string Cell, int Element, World[] Points, long? Width);
    private readonly record struct Handle(int Index, bool Insert);
    private HandleSet? handles;
    private Handle? handleDrag;
    private int activeHandle = -1;
    internal bool HasHandles => handles != null;
    internal event Action<bool>? HandlesChanged;
    internal event Action<string, int, long[][], long?>? ReshapeRequested;

    private bool MatchesSelection(string cell, int element) =>
        selection.Count == 1 && selection[0].Item is { Editable: true } item &&
        item.Cell == cell && item.Element == element;

    internal bool SetupHandles(string cell, int element, StoredGeometry geometry)
    {
        if (!HasCurrentFrame || !MatchesSelection(cell, element) ||
            geometry.Kind is not ("polygon" or "path") ||
            geometry.Kind == "path" && geometry.Width is not > 0 ||
            geometry.Points.Length < (geometry.Kind == "path" ? 2 : 3) ||
            geometry.Points.Any(point => point.Length != 2)) return false;
        Choose(Mode.Select);
        handles = new HandleSet(cell, element, geometry.Points.Select(p => new World(p[0], p[1])).ToArray(),
            geometry.Kind == "path" ? geometry.Width : null);
        HandlesChanged?.Invoke(true);
        InvalidateVisual();
        return true;
    }

    internal void RefreshHandles(long[]? bounds, StoredGeometry geometry, Frame frame, View view)
    {
        // Reshape keeps the record index. Rebind that record to the new frame without
        // picking by screen coordinate, which could select overlapping geometry.
        UpdateBounds(bounds);
        if (handles is { } edit)
        {
            activeHandle = -1;
            handles = edit with {
                Points = geometry.Points.Select(p => new World(p[0], p[1])).ToArray(),
                Width = geometry.Width
            };
        }
        Present(frame, view);
    }

    private void ClearHandles()
    {
        if (handles == null) return;
        if (handleDrag != null) CancelGesture();
        handles = null;
        activeHandle = -1;
        HandlesChanged?.Invoke(false);
        InvalidateVisual();
    }

    private static Point? EdgeHandle(HandleSet edit, View view, int i)
    {
        if (edit.Points.Length >= 4096 || edit.Width != null && i == edit.Points.Length - 1) return null;
        var a = view.Screen(edit.Points[i]);
        var b = view.Screen(edit.Points[(i + 1) % edit.Points.Length]);
        return (b - a).LengthSquared < 28 * 28 ? null : a + (b - a) * 0.5;
    }

    private Handle? HandleAt(Point point)
    {
        if (handles is not { } edit || !HasCurrentFrame) return null;
        var view = Current;
        Handle? nearest = null;
        double best = 8 * 8;
        for (int i = 0; i < edit.Points.Length; i++)
        {
            double distance = (point - view.Screen(edit.Points[i])).LengthSquared;
            if (distance > best) continue;
            best = distance;
            nearest = new Handle(i, false);
        }
        if (nearest != null) return nearest;
        for (int i = 0; i < edit.Points.Length; i++)
        {
            if (EdgeHandle(edit, view, i) is not Point middle) continue;
            double distance = (point - middle).LengthSquared;
            if (distance > best) continue;
            best = distance;
            nearest = new Handle(i + 1, true);
        }
        return nearest;
    }

    private void FinishHandle(Point end, Handle handle)
    {
        bool apply = dragged;
        CancelGesture();
        if (!apply || handles is not { } edit || !HasCurrentFrame) return;
        if (!GridValid)
        {
            DraftError?.Invoke("Enter a positive integer grid step before moving a vertex.");
            return;
        }
        var target = LiveTarget(end, edit.Element).Position;
        if (!handle.Insert && edit.Points[handle.Index] == target) return;
        var points = edit.Points.ToList();
        if (handle.Insert) points.Insert(handle.Index, target);
        else points[handle.Index] = target;
        RequestReshape(edit, points);
    }

    internal bool DeleteHandle()
    {
        if (handles is not { } edit || !HasCurrentFrame || handleDrag != null) return false;
        if (activeHandle < 0)
        {
            DraftError?.Invoke("Click a vertex before pressing Delete.");
            return false;
        }
        int minimum = edit.Width.HasValue ? 2 : 3;
        if (edit.Points.Length <= minimum)
        {
            DraftError?.Invoke($"This shape needs at least {minimum} vertices.");
            return false;
        }
        var points = edit.Points.ToList();
        points.RemoveAt(activeHandle);
        RequestReshape(edit, points);
        return true;
    }

    private void RequestReshape(HandleSet edit, List<World> points)
    {
        if (!MatchesSelection(edit.Cell, edit.Element)) return;
        var coordinates = points.Select(p => new long[] { (long)p.X, (long)p.Y }).ToArray();
        ReshapeRequested?.Invoke(edit.Cell, edit.Element, coordinates, edit.Width);
    }

    private void DrawHandles(DrawingContext dc)
    {
        if (handles is not { } edit) return;
        var view = Current;
        var hover = handleDrag ?? (IsMouseOver ? HandleAt(cursor) : null);
        var moving = dragged ? handleDrag : null;
        var target = moving.HasValue ? LiveTarget(cursor, edit.Element) : default;
        var outline = new StreamGeometry();
        using (var path = outline.Open())
        {
            bool closed = edit.Width == null;
            int count = edit.Points.Length + (moving?.Insert == true ? 1 : 0);
            for (int i = 0; i < count; i++)
            {
                int source = moving is { Insert: true } added && i > added.Index ? i - 1 : i;
                var point = view.Screen(i == moving?.Index ? target.Position : edit.Points[source]);
                if (i == 0) path.BeginFigure(point, closed, closed);
                else path.LineTo(point, true, false);
            }
        }
        if (moving.HasValue)
        {
            dc.PushOpacity(0.18);
            if (edit.Width is long width)
                dc.DrawGeometry(null, new Pen(palette.Selection.Brush, Math.Clamp(width / scale, 1, 1e6)), outline);
            else dc.DrawGeometry(palette.Selection.Brush, null, outline);
            dc.Pop();
        }
        dc.DrawGeometry(null, palette.Halo, outline);
        dc.DrawGeometry(null, palette.Selection, outline);

        var thin = new Pen(palette.Selection.Brush, 1.3);
        for (int i = 0; i < edit.Points.Length; i++)
        {
            if (moving == new Handle(i, false)) continue;
            var point = view.Screen(edit.Points[i]);
            bool active = i == activeHandle || hover == new Handle(i, false);
            double side = active ? 10 : 7;
            var box = new Rect(point.X - side / 2, point.Y - side / 2, side, side);
            if (active) dc.DrawRoundedRectangle(null, palette.Halo, box, 2, 2);
            dc.DrawRoundedRectangle(active ? palette.Selection.Brush : Backdrop, thin, box, 2, 2);
            if (moving != null || EdgeHandle(edit, view, i) is not Point m) continue;
            bool hot = hover == new Handle(i + 1, true);
            dc.PushTransform(new RotateTransform(45, m.X, m.Y));
            dc.DrawRectangle(hot ? palette.Selection.Brush : Backdrop, thin, new Rect(m.X - 3, m.Y - 3, 6, 6));
            dc.Pop();
        }
        if (moving != null) DrawTarget(dc, target);
    }
}
