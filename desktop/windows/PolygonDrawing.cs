using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    private readonly List<World> vertices = [];
    private readonly List<Shape> hits = [];
    private (string Cell, int Id, string? Path, System.Text.Json.JsonElement? Occurrence)? focus;
    private int hitIndex;
    private bool adding;

    internal int Overlap => hits.Count;
    internal int DraftCount => vertices.Count;
    internal event Action<long[][]>? CommitDraft;
    internal event Action? DraftChanged;

    internal void FocusPolygon(string cell, int element) => focus = (cell, element, null, null);

    internal void ApplyEdit(EditReport report, long[]? newBounds)
    {
        var previous = selected?.Item;
        ClearFrame();
        if (report.FocusElement is int id)
        {
            var same = previous?.Cell == report.FocusCell && previous.Element == id;
            focus = (report.FocusCell, id, previous?.Path,
                report.FocusOccurrence ?? (same ? previous?.Occurrence : null));
        }
        bounds = newBounds;
        bookmark = null;
    }

    internal void DrawPolygon(bool enabled)
    {
        adding = enabled;
        vertices.Clear();
        if (enabled)
        {
            hits.Clear();
            selected = null;
            SelectionChanged?.Invoke(null);
            cursor = Middle;
        }
        DraftChanged?.Invoke();
        InvalidateVisual();
    }

    private World GridAt(Point point)
    {
        var p = Current.At(point);
        static decimal Snap(decimal value) => Math.Clamp(
            decimal.Round(value, 0, MidpointRounding.AwayFromZero), long.MinValue, long.MaxValue);
        var q = new World(Snap(p.X), Snap(p.Y));
        if (vertices.Count == 0 || !Keyboard.Modifiers.HasFlag(ModifierKeys.Shift)) return q;
        var a = vertices[^1];
        return decimal.Abs(q.X - a.X) >= decimal.Abs(q.Y - a.Y)
            ? new(q.X, a.Y) : new(a.X, q.Y);
    }

    internal void AddVertex(Point location, bool doubleClick)
    {
        cursor = location;
        var point = GridAt(cursor);
        if (vertices.Count >= 3 && (doubleClick || (Current.Screen(vertices[0]) - cursor).Length < 6))
        {
            FinishPolygon();
            return;
        }
        if (vertices.Count < 8190 && !vertices.Contains(point))
        {
            vertices.Add(point);
            DraftChanged?.Invoke();
            InvalidateVisual();
        }
    }

    internal void Back()
    {
        if (vertices.Count == 0) return;
        vertices.RemoveAt(vertices.Count - 1);
        DraftChanged?.Invoke();
        InvalidateVisual();
    }

    internal void FinishPolygon()
    {
        if (vertices.Count < 3) return;
        CommitDraft?.Invoke(vertices.Select(p => new[] { (long)p.X, (long)p.Y }).ToArray());
    }

    private void PaintPolygon(DrawingContext dc, View view)
    {
        var tip = view.Screen(GridAt(cursor));
        if (vertices.Count > 0)
        {
            var a = view.Screen(vertices[0]);
            var line = new Pen(Ruler.Brush, 1.4) { DashStyle = DashStyles.Dash };
            dc.DrawLine(line, a, tip);
            dc.DrawEllipse(Backdrop, Ruler, a, 5, 5);
            foreach (var p in vertices.Skip(1))
            {
                var b = view.Screen(p);
                dc.DrawLine(Ruler, a, b);
                dc.DrawEllipse(Ruler.Brush, null, b, 3, 3);
                a = b;
            }
            dc.DrawLine(Ruler, a, tip);
        }
        dc.DrawEllipse(Brushes.White, null, tip, 3, 3);
    }
}
