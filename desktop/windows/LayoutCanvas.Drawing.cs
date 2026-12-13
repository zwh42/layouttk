using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace Layouttk;

internal enum Mode { Select, Pan, Rectangle, Polygon, Path, Measure, Marquee }

public sealed partial class LayoutCanvas
{
    internal Mode Tool { get; private set; }
    private bool IsDrawing => Tool is Mode.Rectangle or Mode.Polygon or Mode.Path;
    private readonly List<World> vertices = [];
    internal long GridStep { get; private set; } = 1;
    private long pathWidth = 100;
    internal Func<bool>? CanStartDrawing { get; set; }
    internal event Action<string, long[][]>? DrawRequested;
    internal event Action<string>? DraftError;

    internal void SetGrid(long grid, long width)
    {
        if (grid <= 0 || width <= 0) throw new ArgumentOutOfRangeException();
        if (grid != GridStep) CancelDraft();
        GridStep = grid;
        pathWidth = width;
        InvalidateVisual();
    }

    private Cursor ToolCursor => Tool switch { Mode.Pan => Cursors.Hand, Mode.Measure => Cursors.Pen, _ => Cursors.Cross };

    internal void Choose(Mode tool)
    {
        CancelDraft();
        Tool = tool;
        first = second = null;
        Cursor = ToolCursor;
        InvalidateVisual();
    }

    private void CancelDraft()
    {
        vertices.Clear();
        CancelGesture();
        if (IsMouseCaptured) ReleaseMouseCapture();
        InvalidateVisual();
    }

    // Quantize in DBU before conversion to long, including negative coordinates and edge windows.
    internal World Snap(Point point)
    {
        var at = Current.At(point);
        return new(SnapDbu(at.X), SnapDbu(at.Y));
    }

    private decimal SnapDbu(decimal n) => Math.Clamp(decimal.Round(n / GridStep, MidpointRounding.AwayFromZero),
        long.MinValue / GridStep, long.MaxValue / GridStep) * GridStep;

    private void StartVertex(Point point, bool doubleClick)
    {
        if (CanStartDrawing?.Invoke() == false) return;
        var position = Snap(point);
        if (Tool == Mode.Rectangle)
        {
            vertices.Clear();
            if (CaptureMouse()) vertices.Add(position);
        }
        else if (doubleClick) FinishDraft();
        else if (vertices.Count == 0 || vertices[^1] != position) vertices.Add(position);
        InvalidateVisual();
    }

    private void FinishRectangle(Point end)
    {
        if (vertices.Count != 1) return;
        var opposite = Snap(end);
        if (vertices[0].X == opposite.X || vertices[0].Y == opposite.Y)
        {
            CancelDraft();
            DraftError?.Invoke("Drag a rectangle at least one grid step wide and high.");
            return;
        }
        vertices.Add(opposite);
        FinishDraft();
    }

    private void FinishDraft()
    {
        if (CanStartDrawing?.Invoke() == false) return;
        if (Tool == Mode.Polygon && vertices.Count > 1 && vertices[0] == vertices[^1])
            vertices.RemoveAt(vertices.Count - 1);
        int required = Tool == Mode.Polygon ? 3 : 2;
        if (vertices.Count < required)
        {
            DraftError?.Invoke($"Choose at least {required} distinct vertices or press Escape to cancel.");
            return;
        }
        var points = vertices.Select(p => new long[] { (long)p.X, (long)p.Y }).ToArray();
        CancelDraft();
        DrawRequested?.Invoke(Tool.ToString().ToLowerInvariant(), points);
    }

    private void DrawDraft(DrawingContext dc)
    {
        if (!IsDrawing || !IsMouseOver && vertices.Count == 0) return;
        var snap = Snap(cursor);
        var tip = Current.Screen(snap);
        if (vertices.Count != 0)
        {
            var start = Current.Screen(vertices[0]);
            var guide = new Pen(palette.Selection.Brush, 1.6) { DashStyle = DashStyles.Dash };
            var tint = new SolidColorBrush(((SolidColorBrush)guide.Brush).Color) { Opacity = 0.18 };
            if (Tool == Mode.Rectangle)
            {
                var box = new Rect(start, tip);
                dc.DrawRectangle(tint, guide, box);
                var label = Text($"{Math.Abs(snap.X - vertices[0].X)} × {Math.Abs(snap.Y - vertices[0].Y)} DBU",
                    palette.Selection.Brush);
                var rect = new Rect(box.Left, box.Top - label.Height - 8, label.Width + 12, label.Height + 6);
                dc.DrawRoundedRectangle(Backdrop, null, rect, 4, 4);
                dc.DrawText(label, rect.TopLeft + new Vector(6, 3));
            }
            else
            {
                var shape = new StreamGeometry();
                bool polygon = Tool == Mode.Polygon;
                using (var path = shape.Open())
                {
                    path.BeginFigure(start, polygon, polygon);
                    foreach (var vertex in vertices.Skip(1))
                        path.LineTo(Current.Screen(vertex), true, false);
                    path.LineTo(tip, true, false);
                }
                if (!polygon)
                    dc.DrawGeometry(null, new Pen(tint, Math.Min(pathWidth / scale, 1e6)), shape);
                dc.DrawGeometry(polygon ? tint : null, guide, shape);
            }
            foreach (var vertex in vertices)
                dc.DrawEllipse(Backdrop, palette.Selection, Current.Screen(vertex), 3.5, 3.5);
        }
        dc.DrawEllipse(palette.Selection.Brush, new Pen(Backdrop, 1), tip, 4, 4);
    }

    protected override void OnMouseLeave(MouseEventArgs e)
    {
        base.OnMouseLeave(e);
        Cursor = ToolCursor;
        InvalidateVisual();
    }
}
