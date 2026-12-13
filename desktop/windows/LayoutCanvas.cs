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
    private static readonly Typeface Face = new("Segoe UI");
    private static readonly Palette Dark = new("#17141F", "#302B3C", "#FFBC87", "#F6F4FC",
        "#CBB8FF", "#FF8299", 0.43, "#B498FF", "#74C5C2", "#EDB97B", "#86B6FF", "#F792B4",
        "#B3C98A", "#E39BEF", "#7DC9E1", "#D1B4A7", "#B4BBDA");
    private static readonly Palette Light = new("#FFFFFF", "#ECEAF2", "#944915", "#211D2B",
        "#5725C3", "#CA274A", 0.26, "#6D3DE1", "#18746F", "#945B16", "#2F59A6", "#B33168",
        "#536F21", "#923B9A", "#166E8B", "#875848", "#545E81");

    // Keep layer order constant across appearances. All layers share these few pens and fills.
    private sealed class Palette(string background, string grid, string ruler, string foreground,
        string selection, string difference, double opacity, params string[] swatches)
    {
        public SolidColorBrush Backdrop { get; } = Brush(background);
        public Pen Grid { get; } = new(Brush(grid), 0.8);
        public Pen Ruler { get; } = new(Brush(ruler), 1.8);
        public Pen Highlight { get; } = new(Brush(foreground), 2);
        public Pen Selection { get; } = new(Brush(selection), 2);
        public Pen Difference { get; } = new(Brush(difference), 2);
        public Pen Halo { get; } = new(Brush(background), 4);
        public Ink[] Layers { get; } = swatches.Select(c => new Ink(Brush(c), opacity)).ToArray();
        public Ink Unknown { get; } = new(Brush(foreground), opacity);
    }

    private Palette palette = Light;
    internal bool IsDark => palette == Dark;
    private SolidColorBrush Backdrop => palette.Backdrop;
    private Pen Grid => palette.Grid;
    private Pen Ruler => palette.Ruler;
    private Pen Highlight => palette.Highlight;

    internal void SetDark(bool dark)
    {
        if (dark == IsDark) return;
        palette = dark ? Dark : Light;
        // Repaint the cached geometry in place. Avoid requesting a frame or changing
        // the camera, selection, active ruler or current layer mask.
        if (lastFrame != null) Present(lastFrame, rendered);
        else InvalidateVisual();
    }

    private static SolidColorBrush Brush(string hex)
    {
        var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
        brush.Freeze();
        return brush;
    }
    internal SolidColorBrush Swatch(int index) => palette.Layers[index % palette.Layers.Length].Label;

    private sealed record Shape(Geometry Geometry, Item Item);
    private sealed class Ink(SolidColorBrush color, double opacity)
    {
        public SolidColorBrush Label { get; } = color;
        public Pen Outline { get; } = new(color, 1);
        public Pen Dashed { get; } = new(color, 1) { DashStyle = DashStyles.Dash };
        public Brush Fill { get; } = new SolidColorBrush(color.Color) { Opacity = opacity };
        public Brush Proxy { get; } = new SolidColorBrush(color.Color) { Opacity = 0.1 };
    }
    private readonly Dictionary<(uint, uint), int> colors = [];
    private Frame? lastFrame;
    private readonly List<Shape> shapes = [];
    private DrawingGroup? drawing;
    private Shape? selected;
    private View rendered;
    private long[]? bounds;
    private long[]? bookmark;
    private World center;
    private double scale = 1;
    private double nm = 1;
    private Point? down;
    private World dragStart;
    private bool dragged;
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

    internal void SetDocument(Document doc)
    {
        colors.Clear();
        for (int i = 0; i < doc.Layers.Length; i++)
            colors[(doc.Layers[i].Number, doc.Layers[i].Datatype)] = i;
        nm = doc.DbuNm;
    }

    internal void Reset(long[]? newBounds, bool fit = true)
    {
        CancelDraft();
        ClearFrame();
        bounds = newBounds;
        bookmark = null;
        first = second = null;
        if (fit) Fit();
    }

    internal void Fit(long[]? location = null)
    {
        bookmark = location;
        var box = location ?? bounds ?? [-5000, -5000, 5000, 5000];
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
        if (movingSelection) CancelGesture();
        center = new(Math.Clamp(center.X, long.MinValue, long.MaxValue),
            Math.Clamp(center.Y, long.MinValue, long.MaxValue));
        InvalidateVisual();
        if (ActualWidth > 0 && ActualHeight > 0)
            ViewChanged?.Invoke();
    }

    internal bool HasRuler => first.HasValue && second.HasValue;

    internal void ClearFrame()
    {
        if (movingSelection) CancelGesture();
        drawing = null;
        lastFrame = null;
        selected = secondary = null;
        shapes.Clear();
        SelectionChanged?.Invoke(null);
        InvalidateVisual();
    }

    internal View Snapshot => Current;

    internal void Present(Frame frame, View view)
    {
        lastFrame = frame;
        var previous = selected?.Item;
        var previousB = secondary?.Item;
        selected = secondary = null;
        shapes.Clear();
        rendered = view;
        drawing = new DrawingGroup();
        using var pen = drawing.Open();
        // Keep labels visible and selectable above filled polygons, regardless of file order.
        foreach (var item in frame.Items.Where(i => i.Kind != "text").Concat(frame.Items.Where(i => i.Kind == "text")))
        {
            if (item.Points.Length == 0) continue;
            var ink = colors.TryGetValue((item.Layer[0], item.Layer[1]), out var index)
                ? palette.Layers[index % palette.Layers.Length] : palette.Unknown;
            Point Project(long[] pt) => view.Screen(new(pt[0], pt[1]));
            var start = Project(item.Points[0]);
            Geometry geometry;
            if (item.Kind == "text")
            {
                var label = Text(item.Text is { Length: > 120 } value ? value[..120] + "…" : item.Text ?? "", ink.Label);
                var rect = new Rect(start.X + 2, start.Y - label.Height, label.Width + 5, label.Height);
                pen.DrawRectangle(Backdrop, null, rect);
                pen.DrawText(label, rect.TopLeft);
                geometry = new RectangleGeometry(rect);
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
                pen.DrawGeometry(proxy ? ink.Proxy : ink.Fill, proxy ? ink.Dashed : ink.Outline, geometry);
            }
            var shape = new Shape(geometry, item);
            bool Matches(Item? old) => old != null && old.Path == item.Path && old.Cell == item.Cell
                && old.Element == item.Element && old.Points[0].SequenceEqual(item.Points[0]);
            if (Matches(previous)) selected = shape;
            if (Matches(previousB)) secondary = shape;
            shapes.Add(shape);
        }
        if (selected == null) secondary = null;
        if (movingSelection && (selected == null || previousB != null && secondary == null)) CancelGesture();
        if (previous != null) SelectionChanged?.Invoke(selected?.Item);
        InvalidateVisual();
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
        // Show a coarser multiple of the snap grid when its individual steps are subpixel.
        decimal spacing = GridStep;
        while ((double)spacing / scale < 26) spacing *= 10;
        double gridPitch = (double)spacing / scale;
        var top = view.At(new Point());
        double x0 = -(double)(top.X % spacing) / scale;
        double y0 = (double)(top.Y % spacing) / scale;
        for (double x = x0; x < ActualWidth; x += gridPitch)
            dc.DrawLine(Grid, new Point(x, 0), new Point(x, ActualHeight));
        for (double y = y0; y < ActualHeight; y += gridPitch)
            dc.DrawLine(Grid, new Point(0, y), new Point(ActualWidth, y));

        if (drawing != null)
        {
            dc.PushTransform(DrawingTransform());
            dc.DrawDrawing(drawing);
            Outline(selected);
            Outline(secondary);
            dc.Pop();

            void Outline(Shape? shape)
            {
                if (shape == null) return;
                dc.DrawGeometry(null, palette.Halo, shape.Geometry);
                dc.DrawGeometry(null, palette.Selection, shape.Geometry);
            }
            if (selected != null && secondary != null)
            {
                Badge(selected, "A", false);
                Badge(secondary, "B", true);
            }

            void Badge(Shape shape, string letter, bool right)
            {
                var box = DrawingTransform().TransformBounds(shape.Geometry.Bounds);
                var anchor = right ? box.TopRight : box.TopLeft;
                var point = new Point(Math.Clamp(anchor.X + (right ? 11 : -11), 11, Math.Max(11, ActualWidth - 11)),
                    Math.Clamp(anchor.Y, 11, Math.Max(11, ActualHeight - 11)));
                var glyph = Text(letter, Backdrop);
                dc.DrawEllipse(palette.Selection.Brush, new Pen(Backdrop, 1), point, 10, 10);
                dc.DrawText(glyph, point - new Vector(glyph.Width / 2, glyph.Height / 2));
            }
        }
        DrawGhost(dc);
        DrawDraft(dc);
        if (bookmark is [var x1, var y1, var x2, var y2])
        {
            var rect = new Rect(view.Screen(new(x1, y1)), view.Screen(new(x2, y2)));
            rect.Inflate(4, 4);
            dc.DrawRoundedRectangle(null, palette.Halo, rect, 3, 3);
            dc.DrawRoundedRectangle(null, palette.Difference, rect, 3, 3);
        }
        if (IsKeyboardFocused)
        {
            dc.DrawLine(Highlight, Middle - new Vector(6, 0), Middle + new Vector(6, 0));
            dc.DrawLine(Highlight, Middle - new Vector(0, 6), Middle + new Vector(0, 6));
        }
        double bottom = ActualHeight - 20;
        var scaleLabel = Text(Length(step), Highlight.Brush);
        dc.DrawRoundedRectangle(Backdrop, null, new Rect(11, bottom - 25,
            Math.Max(pitch, scaleLabel.Width) + 14, 31), 5, 5);
        dc.DrawLine(Highlight, new Point(18, bottom), new Point(18 + pitch, bottom));
        dc.DrawText(scaleLabel, new Point(18, bottom - 20));

        if (first is World a)
        {
            World b = second ?? view.At(cursor);
            var p = view.Screen(a);
            var q = view.Screen(b);
            dc.DrawLine(palette.Halo, p, q);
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

    internal void Pick(Point point, bool extend = false)
    {
        if (Tool == Mode.Measure)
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
            var tolerance = new Pen(Highlight.Brush, 5 * scale / rendered.Scale);
            bool Hit(Shape s) => s.Geometry.FillContains(local) || s.Geometry.StrokeContains(tolerance, local);
            if (extend && selected?.Item.Editable == true)
            {
                // Exclude A so a second shape can be selected even inside an overlap.
                secondary = shapes.LastOrDefault(s => s.Item.Editable &&
                    s.Item.Element != selected.Item.Element && Hit(s));
            }
            else
            {
                selected = shapes.LastOrDefault(Hit);
                secondary = null;
            }
            SelectionChanged?.Invoke(selected?.Item);
        }
        InvalidateVisual();
    }

    protected override void OnMouseWheel(MouseWheelEventArgs e)
    {
        Zoom(Math.Pow(1.22, e.Delta / 120.0), e.GetPosition(this));
        e.Handled = true;
    }

    protected override void OnMouseLeftButtonDown(MouseButtonEventArgs e)
    {
        Focus();
        cursor = e.GetPosition(this);
        if (IsDrawing)
        {
            StartVertex(cursor, e.ClickCount == 2);
            e.Handled = true;
            return;
        }
        if (CaptureMouse()) BeginGesture(cursor, Keyboard.Modifiers.HasFlag(ModifierKeys.Shift));
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        cursor = e.GetPosition(this);
        if (IsMouseCaptured)
        {
            if (movingSelection && Keyboard.Modifiers.HasFlag(ModifierKeys.Shift))
            {
                CancelGesture();
                ReleaseMouseCapture();
            }
            else MoveGesture(cursor);
        }
        if (IsDrawing || first.HasValue && !second.HasValue) InvalidateVisual();
        World at = IsDrawing ? Snap(cursor) : Current.At(cursor);
        StatusChanged?.Invoke($"X  {at.X:0}    Y  {at.Y:0}  DBU");
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        if (Tool == Mode.Rectangle && IsMouseCaptured)
        {
            var end = e.GetPosition(this);
            FinishRectangle(end);
            ReleaseMouseCapture();
            return;
        }
        var delta = EndGesture(e.GetPosition(this), Keyboard.Modifiers.HasFlag(ModifierKeys.Shift));
        ReleaseMouseCapture();
        if (delta is World offset) TranslateRequested?.Invoke(offset);
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        CancelGesture();
        if (Tool == Mode.Rectangle && vertices.Count != 0) CancelDraft();
    }

    protected override void OnKeyDown(KeyEventArgs e)
    {
        if (movingSelection) { e.Handled = true; return; }
        switch (e.Key)
        {
            case Key.Left: center = Current.At(Middle - new Vector(48, 0)); break;
            case Key.Right: center = Current.At(Middle + new Vector(48, 0)); break;
            case Key.Down: center = Current.At(Middle + new Vector(0, 48)); break;
            case Key.Up: center = Current.At(Middle - new Vector(0, 48)); break;
            case Key.Enter:
                if (Tool is Mode.Path or Mode.Polygon) FinishDraft();
                else if (Tool != Mode.Pan && !IsDrawing) Pick(Middle, Keyboard.Modifiers.HasFlag(ModifierKeys.Shift));
                e.Handled = true;
                return;
            default: base.OnKeyDown(e); return;
        }
        e.Handled = true;
        Refresh();
    }
}
