using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;

using static Layouttk.Ui;

namespace Layouttk;

internal partial class StackWindow : Window
{
    private sealed class Row(MeshLayer layer)
    {
        public string Label => $"{layer.Pair[0]}/{layer.Pair[1]}   {layer.Name}".TrimEnd();
        public bool Matches(LayerFilter filter) => filter.Matches(layer.Pair[0], layer.Pair[1], layer.Name);
        public string Count => layer.Shapes.ToString("N0");
        public bool Visible { get; set; } = true;
        public double Bottom = layer.BottomNm, Thickness = layer.ThicknessNm, Opacity = layer.Opacity;
        public SolidColorBrush Brush { get; } = new((Color)ColorConverter.ConvertFromString(layer.Color));
        public Model3DGroup Group { get; } = new();
    }

    private readonly Mesh3D mesh;
    private readonly MeshGeometry3D[][] full;
    private readonly Row[] rows;
    private readonly Dictionary<Model3D, Row> owners = [];
    private readonly Model3DGroup stack = new();
    private readonly GeometryModel3D ground;
    private readonly double span, spanNm, width, height;
    private double yaw, tilt, zoom = 1, depth;
    private Vector pan;
    private Point? dragStart;
    private Point previous;
    private bool panning, moved, updating;
    private CancellationTokenSource? section;

    public static async Task<StackWindow> Create(Mesh3D mesh)
    {
        var geometry = await Task.Run(() => StackModel.Build(mesh, default, CancellationToken.None));
        return new StackWindow(mesh, geometry);
    }

    private StackWindow(Mesh3D source, MeshGeometry3D[][] geometry)
    {
        mesh = source;
        full = geometry;
        var box = mesh.Window;
        span = Math.Max(box[2] - box[0], box[3] - box[1]);
        width = (box[2] - box[0]) / span;
        height = (box[3] - box[1]) / span;
        spanNm = span * mesh.DbuNm;
        ground = StackModel.Grid(width, height);
        rows = mesh.Layers.Select(layer => new Row(layer)).ToArray();
        InitializeComponent();
        Title = mesh.Cell + " — " + T("3D View");
        static string Length(double nm) => nm >= 1000 ? $"{nm / 1000:G6} µm" : $"{nm:G6} nm";
        Footprint.Text = Length(width*spanNm) + " × " + Length(height*spanNm);
        Stack.Content = stack;
        Statistics.Text = F($"{mesh.Shapes:N0} shapes · {mesh.Triangles:N0} triangles");
        Surface.SizeChanged += (_, _) => Project();
        Find.TextChanged += (_, _) => Filter();
        LayerList.SelectionChanged += (_, _) => SelectRow();
        Spacing.IsEnabled = rows.Length > 1;
        Spacing.ValueChanged += (_, _) => ArrangeStack();
        ScaleZ.ValueChanged += (_, _) => ArrangeStack();
        ShowGrid.Click += (_, _) => ArrangeStack();
        Glass.Click += (_, _) => ArrangeStack();
        Alpha.ValueChanged += (_, _) => {
            if (updating || LayerList.SelectedItem is not Row row) return;
            row.Opacity = Alpha.Value;
            AlphaText.Text = row.Opacity.ToString("P0");
            ArrangeStack();
        };
        Axis.SelectionChanged += (_, _) => {
            if (updating) return;
            updating = true;
            Slice.Value = .5;
            Flip.IsChecked = Axis.SelectedIndex == 1 ? Math.Sin(yaw) < 0 : Math.Cos(yaw) > 0;
            updating = false;
            UpdateSection();
        };
        Slice.ValueChanged += (_, _) => UpdateSection();
        Flip.Click += (_, _) => UpdateSection();
        Closed += (_, _) => section?.Cancel();
        Loaded += (_, _) => Surface.Focus();
        Restore();
    }

    private void Install(MeshGeometry3D[][] geometry)
    {
        owners.Clear();
        for (int i = 0; i < rows.Length; ++i)
        {
            var row = rows[i];
            row.Group.Children.Clear();
            var material = new DiffuseMaterial(row.Brush);
            foreach (var chunk in geometry[i])
            {
                var model = new GeometryModel3D(chunk, material);
                row.Group.Children.Add(model);
                owners.Add(model, row);
            }
        }
        ArrangeStack();
    }

    private void ArrangeStack()
    {
        if (updating) return;
        var order = rows.OrderBy(row => row.Bottom).ToArray();
        double scale = Math.Pow(2, ScaleZ.Value);
        depth = 0;
        for (int i = 0; i < order.Length; ++i)
        {
            var row = order[i];
            double z = (row.Bottom - order[0].Bottom) / spanNm * scale
                       + Spacing.Value * i / Math.Max(1, rows.Length - 1);
            double h = row.Thickness / spanNm * scale;
            depth = Math.Max(depth, z + h);
            row.Group.Transform = new MatrixTransform3D(new Matrix3D(1, 0, 0, 0, 0, 1, 0, 0, 0, 0, h, 0, 0, 0, z, 1));
            row.Brush.Opacity = row.Opacity * (Glass.IsChecked == true ? .46 : 1);
        }
        SpacingText.Text = Spacing.Value.ToString("P0");
        ScaleText.Text = scale.ToString("G3") + "×";
        Ground.Content = ShowGrid.IsChecked == true ? ground : null;
        stack.Children.Clear();
        if (tilt < 0) Array.Reverse(order);
        foreach (var row in order.OrderBy(row => row.Brush.Opacity < 1))
            if (row.Visible && row.Brush.Opacity > 0) stack.Children.Add(row.Group);
        Project();
    }

    private void Project()
    {
        double w = Math.Max(1, Surface.ActualWidth), h = Math.Max(1, Surface.ActualHeight);
        double a = Math.Sin(yaw), b = Math.Cos(yaw), s = Math.Sin(tilt), c = Math.Cos(tilt);
        static void DrawAxis(System.Windows.Shapes.Line line, TextBlock label, double x, double y)
        {
            line.Visibility = label.Visibility = x*x+y*y < .0064 ? Visibility.Hidden : Visibility.Visible;
            line.X2 = 46+26*x;
            line.Y2 = 46+26*y;
            Canvas.SetLeft(label, 42+36*x);
            Canvas.SetTop(label, 39+36*y);
        }
        DrawAxis(DirectionX, TitleX, b, a*s);
        DrawAxis(DirectionY, TitleY, a, -b*s);
        DrawAxis(DirectionZ, TitleZ, 0, -c);
        var right = new Vector3D(b, a, 0);
        var up = new Vector3D(-a*s, b*s, c);
        var eye = new Vector3D(a*c, -b*c, s);
        double wide = Math.Abs(b)*width + Math.Abs(a)*height;
        double tall = Math.Abs(a*s)*width + Math.Abs(b*s)*height + c*depth;
        double scale = zoom * Math.Min(.86*w/Math.Max(.001, wide), .82*h/Math.Max(.001, tall));
        var center = new Point3D(width/2, height/2, depth/2) - right*(pan.X/scale) + up*(pan.Y/scale);
        double distance = 2 + depth;
        Camera.Width = w/scale;
        Camera.UpDirection = up;
        Camera.LookDirection = -eye;
        Camera.Position = center + eye*distance;
        Camera.FarPlaneDistance = 2*distance;
    }

    private void Preset(string angle)
    {
        yaw = angle == "orbit" ? (width < height ? 62 : 28)*Math.PI/180 : 0;
        tilt = angle switch { "top" => Math.PI/2, "front" => 0, _ => Math.PI*.205 };
        pan = default;
        zoom = 1;
        ArrangeStack();
    }

    private void Angle(object sender, RoutedEventArgs e) => Preset((string)((Button)sender).Tag);
    private void Fit(object sender, RoutedEventArgs e) { pan = default; zoom = 1; Project(); }
    private void Reset(object sender, RoutedEventArgs e) => Restore();

    private void Restore()
    {
        section?.Cancel();
        updating = true;
        Find.Clear();
        for (int i = 0; i < rows.Length; ++i) rows[i] = new Row(mesh.Layers[i]);
        ShowGrid.IsChecked = true;
        Flip.IsChecked = Glass.IsChecked = false;
        Axis.SelectedIndex = 0;
        Slice.Value = .5;
        ScaleZ.Value = 0;
        Spacing.Value = mesh.ExplicitHeights || rows.Length == 1 ? 0 : .24;
        CutControls.Visibility = Visibility.Collapsed;
        Statistics.Visibility = Visibility.Visible;
        HeightMode.Text = T("Illustrative heights");
        updating = false;
        Filter();
        Install(full);
        Preset("orbit");
    }

    private void Filter()
    {
        if (updating) return;
        var filter = new LayerFilter(Find.Text);
        var selected = LayerList.SelectedItem;
        LayerList.ItemsSource = rows.Reverse().Where(row => row.Matches(filter)).ToArray();
        if (selected != null && LayerList.Items.Contains(selected)) LayerList.SelectedItem = selected;
        else if (LayerList.Items.Count != 0) LayerList.SelectedIndex = 0;
    }

    private void SelectRow()
    {
        if (LayerList.SelectedItem is not Row row) return;
        updating = true;
        Selected.Text = row.Label.Split(' ')[0];
        Elevation.Text = row.Bottom.ToString("G7", CultureInfo.InvariantCulture);
        Thickness.Text = row.Thickness.ToString("G7", CultureInfo.InvariantCulture);
        Ink.Text = "#" + row.Brush.Color.ToString()[3..];
        Alpha.Value = row.Opacity;
        AlphaText.Text = row.Opacity.ToString("P0");
        updating = false;
    }

    private void VisibilityChanged(object sender, RoutedEventArgs e) => ArrangeStack();
    private void Only(object sender, RoutedEventArgs e)
    {
        if (LayerList.SelectedItem is Row selected) ShowLayers(selected);
    }
    private void All(object sender, RoutedEventArgs e) => ShowLayers(null);
    private void ShowLayers(Row? only)
    {
        foreach (var row in rows) row.Visible = only == null || row == only;
        LayerList.Items.Refresh();
        ArrangeStack();
    }

    private void ApplyDimensions(object sender, RoutedEventArgs e)
    {
        if (LayerList.SelectedItem is not Row row) return;
        static bool Read(string text, double original, out double value)
        {
            value = original;
            return text == original.ToString("G7", CultureInfo.InvariantCulture) ||
                   double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out value);
        }
        if (!Read(Elevation.Text, row.Bottom, out double z) || !Read(Thickness.Text, row.Thickness, out double h) ||
            !double.IsFinite(z) || !(z + h > z) || (float)(h / spanNm / 8) == 0 ||
            !float.IsFinite((float)((rows.Max(r => r == row ? z+h : r.Bottom+r.Thickness)
                                - rows.Min(r => r == row ? z : r.Bottom)) / spanNm * 128)))
        {
            MessageBox.Show(this, T("Enter a finite bottom and a positive thickness in nm."), T("3D View"));
            return;
        }
        var hex = Ink.Text.Trim();
        if (hex.Length != 7 || hex[0] != '#' || !hex[1..].All(Uri.IsHexDigit))
        {
            MessageBox.Show(this, T("Enter a color as #RRGGBB."), T("3D View"));
            return;
        }
        row.Brush.Color = (Color)ColorConverter.ConvertFromString(hex);
        row.Bottom = z;
        row.Thickness = h;
        HeightMode.Text = T("Custom heights");
        ArrangeStack();
    }

    private void SetCoordinate(object sender, KeyEventArgs e)
    {
        int i = Axis.SelectedIndex - 1;
        if (e.Key != Key.Enter || i < 0) return;
        e.Handled = true;
        if (long.TryParse(Coordinate.Text, out long number) && number >= mesh.Window[i] && number <= mesh.Window[i+2])
            Slice.Value = (number - mesh.Window[i]) / (double)(mesh.Window[i+2] - mesh.Window[i]);
        else
            MessageBox.Show(this, T("Enter a coordinate inside the DBU window."), T("3D View"));
    }

    // WPF has no programmable mesh clip stage. Coalesce slider changes and
    // cancel stale cuts. Camera and Z adjustments never enter this path.
    private async void UpdateSection()
    {
        if (updating) return;
        section?.Cancel();
        int i = Axis.SelectedIndex - 1;
        Statistics.Visibility = i < 0 ? Visibility.Visible : Visibility.Collapsed;
        CutControls.Visibility = i < 0 ? Visibility.Collapsed : Visibility.Visible;
        if (i < 0) { Install(full); return; }
        long offset = (long)Math.Round(Slice.Value * (mesh.Window[i+2] - mesh.Window[i]), MidpointRounding.AwayFromZero);
        Coordinate.Text = (mesh.Window[i] + offset).ToString(CultureInfo.InvariantCulture);
        var cut = new StackCut(i+1, (float)(offset / span), Flip.IsChecked == true);
        using var pending = new CancellationTokenSource();
        section = pending;
        try
        {
            await Task.Delay(45, pending.Token);
            var geometry = await Task.Run(() => StackModel.Build(mesh, cut, pending.Token), pending.Token);
            if (!pending.IsCancellationRequested) Install(geometry);
        }
        catch (OperationCanceledException) when (pending.IsCancellationRequested) { }
        catch (Exception error)
        {
            if (!pending.IsCancellationRequested) MessageBox.Show(this, error.Message, T("3D View"));
        }
        finally { if (section == pending) section = null; }
    }

    private void StartDrag(object sender, MouseButtonEventArgs e)
    {
        Surface.Focus();
        panning = e.ChangedButton != MouseButton.Left || Keyboard.Modifiers.HasFlag(ModifierKeys.Shift);
        moved = false;
        dragStart = previous = e.GetPosition(Surface);
        Surface.CaptureMouse();
    }

    private void MoveDrag(object sender, MouseEventArgs e)
    {
        if (!Surface.IsMouseCaptured || dragStart is not Point start) return;
        Point current = e.GetPosition(Surface);
        if (!moved && (current-start).Length < 2) return;
        moved = true;
        Vector delta = current - previous;
        previous = current;
        if (panning) pan += delta;
        else
        {
            yaw += delta.X * .008;
            bool below = tilt < 0;
            tilt = Math.Clamp(tilt + delta.Y * .008, -Math.PI/2, Math.PI/2);
            if (below != (tilt < 0)) { ArrangeStack(); return; }
        }
        Project();
    }

    private void EndDrag(object sender, MouseButtonEventArgs e)
    {
        Surface.ReleaseMouseCapture();
        if (dragStart is not null && !panning && !moved)
        {
            // A ray is queried only for a click. Pointer movement is handled by
            // the surrounding Grid so WPF never walks the mesh while orbiting.
            VisualTreeHelper.HitTest(Scene, null, result => {
                if (result is not RayMeshGeometry3DHitTestResult hit || !owners.TryGetValue(hit.ModelHit, out var row))
                    return HitTestResultBehavior.Continue;
                Find.Clear();
                LayerList.SelectedItem = row;
                LayerList.ScrollIntoView(row);
                return HitTestResultBehavior.Stop;
            }, new PointHitTestParameters(e.GetPosition(Scene)));
        }
        dragStart = null;
    }

    private void ZoomBy(double factor, Vector offset)
    {
        double next = Math.Clamp(zoom*factor, .08, 4096);
        pan = offset - (offset-pan)*(next/zoom);
        zoom = next;
        Project();
    }

    private void Zoom(object sender, MouseWheelEventArgs e)
    {
        ZoomBy(Math.Pow(1.16, e.Delta / 120.0),
            e.GetPosition(Surface) - new Point(Surface.ActualWidth/2, Surface.ActualHeight/2));
        e.Handled = true;
    }

    private void KeyPressed(object sender, KeyEventArgs e)
    {
        if (Keyboard.FocusedElement is TextBox) return;
        switch (e.Key)
        {
            case Key.F: case Key.D0: Fit(this, e); break;
            case Key.X: Axis.SelectedIndex = Axis.SelectedIndex == 0 ? 1 : 0; break;
            case Key.T: Glass.IsChecked = Glass.IsChecked != true; ArrangeStack(); break;
            case Key.G: ShowGrid.IsChecked = ShowGrid.IsChecked != true; ArrangeStack(); break;
            case Key.D1: Preset("orbit"); break;
            case Key.D2: Preset("top"); break;
            case Key.D3: Preset("front"); break;
            case Key.Add: case Key.OemPlus: ZoomBy(1.3, default); break;
            case Key.Subtract: case Key.OemMinus: ZoomBy(1/1.3, default); break;
            default: return;
        }
        e.Handled = true;
    }

    internal void SmokeTest()
    {
        if (new LayerFilter("1").Matches(10, 0, "Metal1") || !new LayerFilter("core，1/10").Matches(1, 10, null))
            throw new InvalidDataException("Inconsistent 3D layer search");
        if (!full.SelectMany(list => list).All(m => m.IsFrozen) ||
            full.SelectMany(list => list).Sum(m => m.TriangleIndices.Count) != mesh.Triangles*3)
            throw new InvalidDataException("Inconsistent native 3D mesh");
        ShowLayers(rows[0]);
        Preset("top");
        ZoomBy(1.5, default);
        if (stack.Children.Count != 1 || Camera.Width <= 0 || zoom != 1.5)
            throw new InvalidDataException("3D native camera or visibility failed");
        Restore();
    }
}
