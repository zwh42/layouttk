using System.Globalization;
using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace Layouttk;

// Keep DBU offsets exact even for a small window far from the origin.
internal readonly record struct World(decimal X, decimal Y);
internal readonly record struct View(World Center, double Scale, double Width, double Height)
{
    public Point Screen(World p) => new(Width / 2 + (double)(p.X - Center.X) / Scale,
        Height / 2 - (double)(p.Y - Center.Y) / Scale);
    public World At(Point p) => new(Center.X + (decimal)((p.X - Width / 2) * Scale),
        Center.Y - (decimal)((p.Y - Height / 2) * Scale));

    public long[]? ClipWindow(Point a, Point b)
    {
        var area = Rect.Intersect(new Rect(a, b), new Rect(0, 0, Width, Height));
        if (area.IsEmpty || area.Width < 3 || area.Height < 3) return null;
        static long Clamp(decimal n) => (long)Math.Clamp(n, long.MinValue, long.MaxValue);
        var min = At(area.BottomLeft);
        var max = At(area.TopRight);
        long[] box = [Clamp(decimal.Floor(min.X)), Clamp(decimal.Floor(min.Y)),
                      Clamp(decimal.Ceiling(max.X)), Clamp(decimal.Ceiling(max.Y))];
        return box[0] < box[2] && box[1] < box[3] ? box : null;
    }

    public long[] Window()
    {
        static long Clamp(decimal n) => (long)Math.Clamp(n, long.MinValue, long.MaxValue);
        var min = At(new Point(0, Height));
        var max = At(new Point(Width, 0));
        return [Clamp(decimal.Floor(min.X)), Clamp(decimal.Floor(min.Y)),
                Clamp(decimal.Ceiling(max.X)), Clamp(decimal.Ceiling(max.Y))];
    }
}

public sealed partial class LayoutCanvas : FrameworkElement
{
    private static readonly SolidColorBrush Backdrop = Brush("#0F1724");
    private static readonly Pen Grid = new(Brush("#263449"), 0.8);
    private static readonly Pen Ruler = new(Brush("#FFD166"), 1.6);
    private static readonly Pen Highlight = new(Brushes.White, 2);
    private static readonly Pen Edge = new(Backdrop, 1);
    private static readonly Pen Marker = new(Brush("#FF5C64"), 2) { DashStyle = DashStyles.Dash };
    private static readonly Typeface Face = new("Segoe UI");
    private static readonly string[] Palette = [
        "#55D9F6", "#B199FF", "#FFCB70", "#59E2AC", "#FF8789", "#81A6FF",
        "#82A0BE", "#E2F29D", "#DE97E9", "#72D0C0", "#FEA07A", "#95C1FF"
    ];
    private static SolidColorBrush Brush(string hex)
    {
        var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
        brush.Freeze();
        return brush;
    }
    internal static SolidColorBrush Swatch(Layer layer, int index) => Brush(layer.Color ?? Palette[index % Palette.Length]);

    private sealed record Shape(Geometry Geometry, Item Item);
    private sealed class Ink(SolidColorBrush color)
    {
        public SolidColorBrush Label { get; } = color;
        public Pen Outline { get; } = new(color, 1);
        public Pen Dashed { get; } = new(color, 1) { DashStyle = DashStyles.Dash };
        public Brush Fill { get; } = new SolidColorBrush(color.Color) { Opacity = 0.48 };
        public Brush Proxy { get; } = new SolidColorBrush(color.Color) { Opacity = 0.1 };
    }
    private readonly Dictionary<(uint, uint), Ink> colors = [];
    private static readonly Ink Unknown = new(Brushes.LightGray);
    private readonly List<Shape> shapes = [];
    private DrawingGroup? drawing;
    private Shape? selected;
    internal Item? Selection => selected?.Item;
    private View rendered;
    private long[]? bounds;
    private long[]? bookmark;
    private World center;
    private double scale = 1;
    private double nm = 1;
    private Point? down;
    private World dragStart;
    private bool dragged;
    private bool measuring, clipping;
    internal event Action<long[]>? ClipRequested;
    private World? first, second;
    private Point cursor;
    private View Current => new(center, scale, ActualWidth, ActualHeight);
    private Point Middle => new(ActualWidth / 2, ActualHeight / 2);
    internal event Action? ViewChanged;
    internal event Action<string>? StatusChanged;
    internal event Action<Item?>? SelectionChanged;

    public LayoutCanvas()
    {
        Focusable = true;
        ClipToBounds = true;
        Cursor = Cursors.Cross;
        SizeChanged += (_, _) => Refresh();
    }

    private bool readOnly;

    internal void SetDocument(Document doc)
    {
        readOnly = doc.ReadOnly;
        SetColors(doc.Layers);
        nm = doc.DbuNm;
    }

    internal void SetColors(Layer[] layers)
    {
        colors.Clear();
        for (int i = 0; i < layers.Length; i++)
            colors[(layers[i].Number, layers[i].Datatype)] = new Ink(Swatch(layers[i], i));
    }

    internal void Reset(long[]? newBounds)
    {
        ClearFrame();
        bounds = newBounds;
        first = second = null;
        Fit();
    }

    internal void Fit(long[]? location = null)
    {
        bookmark = location;
        var box = location ?? bounds ?? [-1000, -1000, 1000, 1000];
        center = new(((decimal)box[0] + box[2]) / 2, ((decimal)box[1] + box[3]) / 2);
        scale = Math.Max(0.01, Math.Max(
            (double)((decimal)box[2] - box[0]) / Math.Max(1, ActualWidth - 96),
            (double)((decimal)box[3] - box[1]) / Math.Max(1, ActualHeight - 96)));
        Refresh();
    }

    internal void Zoom(double multiplier, Point? location = null)
    {
        var anchor = location ?? Middle;
        var fixedPoint = Current.At(anchor);
        scale = Math.Clamp(scale / multiplier, 0.01, 2e19);
        var after = Current.At(anchor);
        center = new(center.X + fixedPoint.X - after.X, center.Y + fixedPoint.Y - after.Y);
        Refresh();
    }

    private void Refresh()
    {
        center = new(Math.Clamp(center.X, long.MinValue, long.MaxValue),
            Math.Clamp(center.Y, long.MinValue, long.MaxValue));
        InvalidateVisual();
        if (ActualWidth > 0 && ActualHeight > 0)
            ViewChanged?.Invoke();
    }

    internal void MeasureTool(bool enabled, bool svg = false)
    {
        DrawPolygon(false);
        clipping = svg;
        down = null;
        if (IsMouseCaptured) ReleaseMouseCapture();
        measuring = enabled;
        first = second = null;
        Cursor = enabled ? Cursors.Pen : Cursors.Cross;
        InvalidateVisual();
    }

    internal void ClearFrame()
    {
        drawing = null;
        selected = null;
        focus = null;
        hits.Clear();
        shapes.Clear();
        SelectionChanged?.Invoke(null);
        InvalidateVisual();
    }

    internal View Snapshot => Current;

    internal void Present(Frame frame, View view)
    {
        var previous = selected?.Item;
        selected = null;
        hits.Clear();
        shapes.Clear();
        rendered = view;
        drawing = new DrawingGroup();
        using var pen = drawing.Open();
        // Keep large floorplan fills faint regardless of zoom, like the AppKit canvas.
        double wide = bounds is { Length: 4 } b ? (double)((decimal)b[2] - b[0]) * 0.65 / view.Scale : double.PositiveInfinity;
        double tall = bounds is { Length: 4 } h ? (double)((decimal)h[3] - h[1]) * 0.65 / view.Scale : double.PositiveInfinity;
        var occupied = new HashSet<(int, int)>();
        // Paint lower layers last, then labels. Picking visits the reverse order.
        foreach (var item in frame.Items.OrderBy(i => i.Kind == "text")
            .ThenByDescending(i => i.Layer[0]).ThenByDescending(i => i.Layer[1]))
        {
            if (item.Points.Length == 0) continue;
            var ink = colors.GetValueOrDefault((item.Layer[0], item.Layer[1]), Unknown);
            Point Project(long[] pt) => view.Screen(new(pt[0], pt[1]));
            var start = Project(item.Points[0]);
            Geometry geometry;
            if (item.Kind == "text")
            {
                geometry = DrawLabel(pen, view, start, item.Text ?? "", ink, occupied);
            }
            else
            {
                var polygon = new StreamGeometry();
                using (var path = polygon.Open())
                {
                    path.BeginFigure(start, true, true);
                    for (int i = 1; i < item.Points.Length; i++)
                        path.LineTo(Project(item.Points[i]), true, false);
                }
                polygon.Freeze();
                geometry = polygon;
                var proxy = item.Kind == "proxy";
                var box = geometry.Bounds;
                bool floorplan = box.Width > wide && box.Height > tall;
                pen.DrawGeometry(proxy || floorplan ? ink.Proxy : ink.Fill, proxy ? ink.Dashed : ink.Outline, geometry);
            }
            var shape = new Shape(geometry, item);
            if (previous != null && previous.Path == item.Path && previous.Cell == item.Cell
                && previous.Element == item.Element && previous.Points[0].SequenceEqual(item.Points[0]))
                selected = shape;
            if (focus is { } target && item.Kind == "polygon" && item.Cell == target.Cell
                && item.Element == target.Id && (target.Occurrence is { } expected
                    ? item.Occurrence is { } actual && System.Text.Json.JsonElement.DeepEquals(expected, actual)
                    : selected == null || target.Path == item.Path))
                selected = shape;
            shapes.Add(shape);
        }
        if (focus != null)
        {
            focus = null;
            SelectionChanged?.Invoke(selected?.Item);
        }
        if (previous != null && selected == null) SelectionChanged?.Invoke(null);
        InvalidateVisual();
    }

    private Geometry DrawLabel(DrawingContext pen, View view, Point anchor, string text, Ink ink,
                               HashSet<(int, int)> occupied)
    {
        // Keep every anchor selectable, even when two labels would overlap.
        pen.DrawEllipse(ink.Label, null, anchor, 1.75, 1.75);
        var hit = new Rect(anchor.X - 3, anchor.Y - 3, 6, 6);
        if (text.Length == 0 || anchor.X < 0 || anchor.Y < 19 || anchor.X > view.Width || anchor.Y > view.Height)
            return new RectangleGeometry(hit);

        int limit = view.Scale * nm > 150 ? 14 : 36;
        if (text.Length > limit)
        {
            int end = char.IsHighSurrogate(text[limit - 2]) ? limit - 2 : limit - 1;
            text = text[..end] + "…";
        }
        var label = Text(text.ReplaceLineEndings(" "), ink.Label);
        var box = new Rect(anchor.X + 3, anchor.Y - label.Height - 4, label.Width + 6, label.Height + 2);
        if (box.Right > view.Width) return new RectangleGeometry(hit);
        int x0 = (int)(box.Left / 20), x1 = (int)((box.Right + 4) / 20);
        int y0 = (int)(box.Top / 18), y1 = (int)((box.Bottom + 3) / 18);
        for (int x = x0; x <= x1; ++x)
            for (int y = y0; y <= y1; ++y)
                if (occupied.Contains((x, y))) return new RectangleGeometry(hit);
        for (int x = x0; x <= x1; ++x)
            for (int y = y0; y <= y1; ++y) occupied.Add((x, y));

        pen.DrawRectangle(Backdrop, null, box);
        pen.DrawText(label, box.TopLeft + new Vector(3, 1));
        return new GeometryGroup { FillRule = FillRule.Nonzero,
            Children = { new RectangleGeometry(hit), new RectangleGeometry(box) } };
    }

    private MatrixTransform DrawingTransform()
    {
        var factor = rendered.Scale / scale;
        var position = Current.Screen(rendered.Center);
        return new MatrixTransform(factor, 0, 0, factor,
            position.X - factor * rendered.Width / 2, position.Y - factor * rendered.Height / 2);
    }

    private FormattedText Text(string text, Brush color) => new(text, CultureInfo.CurrentCulture,
        FlowDirection.LeftToRight, Face, 12, color, VisualTreeHelper.GetDpi(this).PixelsPerDip);

    private string Length(double dbu) => (dbu * nm) switch {
        >= 1e6 => $"{dbu * nm / 1e6:0.###} mm",
        >= 1000 => $"{dbu * nm / 1000:0.###} µm",
        _ => $"{dbu * nm:0.###} nm"
    };

    protected override void OnRender(DrawingContext dc)
    {
        dc.DrawRectangle(Backdrop, null, new Rect(RenderSize));
        var view = Current;
        var order = Math.Pow(10, Math.Floor(Math.Log10(70 * scale)));
        var step = order * ((70 * scale / order) switch { <= 1 => 1, <= 2 => 2, <= 5 => 5, _ => 10 });
        var pitch = step / scale;
        var top = view.At(new Point());
        double x0 = -(double)(top.X % (decimal)step) / scale;
        double y0 = (double)(top.Y % (decimal)step) / scale;
        for (double x = x0; x < ActualWidth; x += pitch)
            dc.DrawLine(Grid, new Point(x, 0), new Point(x, ActualHeight));
        for (double y = y0; y < ActualHeight; y += pitch)
            dc.DrawLine(Grid, new Point(0, y), new Point(ActualWidth, y));

        if (drawing != null)
        {
            dc.PushTransform(DrawingTransform());
            dc.DrawDrawing(drawing);
            if (selected != null) dc.DrawGeometry(null, Highlight, selected.Geometry);
            dc.Pop();
            if (!readOnly && selected?.Item is { Kind: "polygon", Points.Length: <= 64 } item)
            {
                foreach (var vertex in item.Points)
                {
                    var p = view.Screen(new(vertex[0], vertex[1]));
                    dc.DrawRectangle(Brushes.White, Edge, new Rect(p.X-3, p.Y-3, 6, 6));
                }
            }
        }
        if (bookmark is [var x1, var y1, var x2, var y2])
        {
            var rect = new Rect(view.Screen(new(x1, y1)), view.Screen(new(x2, y2)));
            rect.Inflate(4, 4);
            dc.DrawRoundedRectangle(null, Marker, rect, 3, 3);
        }
        if (IsKeyboardFocused)
        {
            dc.DrawLine(Grid, Middle - new Vector(6, 0), Middle + new Vector(6, 0));
            dc.DrawLine(Grid, Middle - new Vector(0, 6), Middle + new Vector(0, 6));
        }
        double bottom = ActualHeight - 20;
        dc.DrawLine(Highlight, new Point(18, bottom), new Point(18 + pitch, bottom));
        dc.DrawText(Text(Length(step), Brushes.White), new Point(18, bottom - 20));

        if (adding) PaintPolygon(dc, view);
        if (clipping && down is Point start && view.ClipWindow(start, cursor) is long[] boxDbu)
        {
            var rect = new Rect(view.Screen(new(boxDbu[0], boxDbu[1])),
                                view.Screen(new(boxDbu[2], boxDbu[3])));
            var border = new Pen(Brushes.White, 1.5) { DashStyle = DashStyles.Dash };
            var mask = new GeometryGroup { FillRule = FillRule.EvenOdd,
                Children = { new RectangleGeometry(new Rect(RenderSize)), new RectangleGeometry(rect) } };
            dc.DrawGeometry(new SolidColorBrush(Color.FromArgb(110, 0, 0, 0)), null, mask);
            dc.DrawRectangle(null, new Pen(Backdrop, 3), rect);
            dc.DrawRectangle(null, border, rect);
            var width = Length((double)((decimal)boxDbu[2] - boxDbu[0]));
            var height = Length((double)((decimal)boxDbu[3] - boxDbu[1]));
            var label = Text($"{width} × {height}  ·  SVG", Brushes.White);
            var badge = new Rect(Math.Max(0, Math.Min(rect.Left, ActualWidth - label.Width - 12)),
                Math.Max(0, rect.Top - label.Height - 10), label.Width + 12, label.Height + 6);
            dc.DrawRectangle(Backdrop, null, badge);
            dc.DrawText(label, badge.TopLeft + new Vector(6, 3));
        }
        if (first is World a)
        {
            World b = second ?? view.At(cursor);
            var p = view.Screen(a);
            var q = view.Screen(b);
            dc.DrawLine(Ruler, p, q);
            dc.DrawEllipse(Ruler.Brush, null, p, 3, 3);
            dc.DrawEllipse(Ruler.Brush, null, q, 3, 3);
            double length = double.Hypot((double)(b.X - a.X), (double)(b.Y - a.Y));
            var label = Text($"{Length(length)}   {length:0.##} DBU", Ruler.Brush);
            var box = new Rect((p.X + q.X - label.Width) / 2 - 6, (p.Y + q.Y) / 2 - label.Height - 12,
                label.Width + 12, label.Height + 6);
            dc.DrawRoundedRectangle(Backdrop, null, box, 5, 5);
            dc.DrawText(label, box.TopLeft + new Vector(6, 3));
        }
    }

    private void Pick(Point point)
    {
        if (measuring)
        {
            if (first is null || second != null)
            {
                first = Current.At(point);
                second = null;
            }
            else second = Current.At(point);
        }
        else if (drawing != null && DrawingTransform().Inverse is { } inverse)
        {
            var local = inverse.Transform(point);
            var tolerance = new Pen(Brushes.White, 5 * scale / rendered.Scale);
            hits.Clear();
            for (int i = shapes.Count - 1; i >= 0; --i)
            {
                var shape = shapes[i];
                if (shape.Geometry.FillContains(local) || shape.Geometry.StrokeContains(tolerance, local))
                    hits.Add(shape);
            }
            hitIndex = 0;
            selected = hits.FirstOrDefault();
            SelectionChanged?.Invoke(selected?.Item);
        }
        InvalidateVisual();
    }

    protected override void OnMouseWheel(MouseWheelEventArgs e)
    {
        if (clipping && down != null) return;
        Zoom(Math.Pow(1.22, e.Delta / 120.0), e.GetPosition(this));
        e.Handled = true;
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        Focus();
        if (adding)
        {
            AddVertex(e.GetPosition(this), e.ClickCount > 1);
            e.Handled = true;
            return;
        }
        down = cursor = e.GetPosition(this);
        dragStart = center;
        dragged = false;
        CaptureMouse();
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        cursor = e.GetPosition(this);
        if (down is Point start && IsMouseCaptured)
        {
            Vector d = cursor - start;
            if (d.Length > 3) dragged = true;
            if (clipping) InvalidateVisual();
            else if (dragged)
            {
                center = new(dragStart.X - (decimal)(d.X * scale), dragStart.Y + (decimal)(d.Y * scale));
                Refresh();
            }
        }
        if (adding || (first.HasValue && !second.HasValue)) InvalidateVisual();
        World at = adding ? GridAt(cursor) : Current.At(cursor);
        StatusChanged?.Invoke($"X  {at.X:0}    Y  {at.Y:0}  DBU");
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        var end = e.GetPosition(this);
        var box = clipping && down is Point start ? Current.ClipWindow(start, end) : null;
        if (!clipping && down != null && !dragged) Pick(end);
        ReleaseMouseCapture();
        InvalidateVisual();
        if (box != null) ClipRequested?.Invoke(box);
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        down = null;
        InvalidateVisual();
    }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        switch (e.Key)
        {
            case Key.Left: center = Current.At(Middle - new Vector(48, 0)); break;
            case Key.Right: center = Current.At(Middle + new Vector(48, 0)); break;
            case Key.Down: center = Current.At(Middle + new Vector(0, 48)); break;
            case Key.Up: center = Current.At(Middle - new Vector(0, 48)); break;
            case Key.Space when hits.Count > 1:
                hitIndex = (hitIndex + 1) % hits.Count;
                selected = hits[hitIndex];
                SelectionChanged?.Invoke(selected.Item);
                InvalidateVisual();
                e.Handled = true;
                return;
            case Key.Enter:
                if (adding) FinishPolygon();
                else if (!clipping) Pick(Middle);
                e.Handled = true;
                return;
            default: base.OnKeyDown(e); return;
        }
        e.Handled = true;
        Refresh();
    }
}
