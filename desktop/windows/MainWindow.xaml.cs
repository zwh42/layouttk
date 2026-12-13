using Microsoft.Win32;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

namespace Layouttk;

public partial class MainWindow : Window
{
    private sealed class LayerRow(Layer layer, Brush color)
    {
        public Brush Color { get; } = color;
        public string Label => $"{layer}   {layer.Name}".TrimEnd();
        public bool Shown { get; set; } = true;
        public uint[] Pair => [layer.Number, layer.Datatype];
    }

    private readonly Engine engine = new();
    private readonly DispatcherTimer refresh = new() { Interval = TimeSpan.FromMilliseconds(28) };
    private Dictionary<string, Cell> cells = [];
    private LayerRow[] layers = [];
    private readonly Dictionary<string, string?> parent = [];
    private Cell? active;
    private long revision;
    private bool busy;
    private bool rendering;
    private bool closing;
    private bool smoke;

    public MainWindow()
    {
        InitializeComponent();
        Canvas.ViewChanged += QueueFrame;
        Canvas.StatusChanged += s => Pointer.Text = s;
        Canvas.SelectionChanged += Inspect;
        Example.Visibility = Engine.Example == null ? Visibility.Collapsed : Visibility.Visible;
        refresh.Tick += Render;
    }

    private async void OnLoaded(object sender, RoutedEventArgs e)
    {
        var args = Environment.GetCommandLineArgs().Skip(1).ToArray();
        if (args is ["--smoke-test", var sample])
        {
            smoke = true;
            try
            {
                await SmokeTest(sample);
                Application.Current.Shutdown(0);
            }
            catch (Exception error)
            {
                Console.Error.WriteLine(error);
                Application.Current.Shutdown(1);
            }
        }
        else if (args.Length > 0) await Open(args[0]);
    }

    protected override void OnClosed(EventArgs e)
    {
        closing = true;
        refresh.Stop();
        engine.Dispose();
        base.OnClosed(e);
    }

    private string? Browse(string title)
    {
        var picker = new OpenFileDialog {
            Title = title,
            Filter = "GDSII and OASIS|*.gds;*.gds2;*.gdsii;*.oas;*.oasis|All files|*.*"
        };
        return picker.ShowDialog(this) == true ? picker.FileName : null;
    }

    private async void OpenClicked(object sender, RoutedEventArgs e)
    {
        if (!busy && Browse("Open layout") is string file) await Open(file);
    }

    private async void ExampleClicked(object sender, RoutedEventArgs e)
    {
        if (Engine.Example is string file) await Open(file);
    }

    private async void OnDrop(object sender, DragEventArgs e)
    {
        if (!busy && e.Data.GetData(DataFormats.FileDrop) is string[] files && files.Length > 0)
            await Open(files[0]);
    }

    private async Task Run(string label, Func<Task> work)
    {
        if (busy || closing) return;
        busy = true;
        OpenButton.IsEnabled = Welcome.IsEnabled = Example.IsEnabled = false;
        Workspace.IsEnabled = Analysis.IsEnabled = Tools.IsEnabled = false;
        refresh.Stop();
        revision++;
        Status.Text = label;
        try { await work(); }
        catch (Exception error)
        {
            if (!closing)
                MessageBox.Show(this, error.Message, "layouttk", MessageBoxButton.OK, MessageBoxImage.Warning);
        }
        finally
        {
            busy = false;
            OpenButton.IsEnabled = Welcome.IsEnabled = Example.IsEnabled = Workspace.IsEnabled = true;
            Analysis.IsEnabled = Tools.IsEnabled = active != null;
            if (!closing) QueueFrame();
        }
    }

    private Task Open(string file) => Run($"Opening {Path.GetFileName(file)}…", async () =>
    {
        var next = await engine.Open(file);
        if (!closing) LoadDocument(file, next);
    });

    private void LoadDocument(string file, Document doc)
    {
        active = null;
        Title = $"{Path.GetFileName(file)} — layouttk";
        FileInfo.Text = $"{Path.GetFileName(file)}\n{doc.DbuNm:G8} nm/DBU\n" +
            $"{doc.Cells.Length:N0} cells    {doc.Layers.Length:N0} layers";
        FileInfo.ToolTip = file;
        Welcome.Visibility = Visibility.Collapsed;
        Workspace.Visibility = Visibility.Visible;
        Workspace.UpdateLayout();
        Canvas.SetDocument(doc);
        MeasureButton.IsChecked = false;
        Canvas.MeasureTool(false);
        Canvas.ClearFrame();
        Pointer.Text = Scale.Text = "";
        layers = doc.Layers.Select((l, i) => new LayerRow(l, LayoutCanvas.Swatch(i))).ToArray();
        Layers.ItemsSource = layers;
        cells = doc.Cells.ToDictionary(c => c.Name);
        Cells.Items.Clear();
        parent.Clear();
        foreach (string name in doc.TopCells)
        {
            Cells.Items.Add(Node(name));
            parent.Add(name, null);
        }
        // One path per definition lets a text bookmark reach a nested cell without
        // eagerly materializing the potentially huge expanded instance tree.
        var queue = new Queue<string>(doc.TopCells);
        while (queue.TryDequeue(out var name))
            foreach (var child in cells[name].Dependencies)
                if (parent.TryAdd(child, name)) queue.Enqueue(child);
        if (Cells.Items.Count > 0)
        {
            SelectCell(cells[doc.TopCells[0]]);
            ((TreeViewItem)Cells.Items[0]).IsSelected = true;
        }
        else
        {
            ReportTitle.Text = "Empty layout";
            Report.Text = "The document has no top cells.";
            Locations.Children.Clear();
        }
    }

    private TreeViewItem Node(string name)
    {
        var node = new TreeViewItem { Header = name, Tag = name, ToolTip = name };
        if (!cells.TryGetValue(name, out var cell) || cell.Dependencies.Length == 0) return node;
        node.Items.Add("…");
        node.Expanded += (_, e) => { if (e.OriginalSource == node) Expand(node); };
        return node;
    }

    private void Expand(TreeViewItem node)
    {
        if (node.Items.Count != 1 || node.Items[0] is not string) return;
        node.Items.Clear();
        foreach (string child in cells[(string)node.Tag].Dependencies)
            node.Items.Add(Node(child));
    }

    private void Jump(Location location)
    {
        var path = new Stack<string>();
        for (string? name = location.Cell; name != null; name = parent[name]) path.Push(name);
        var items = Cells.Items;
        while (path.TryPop(out var name))
        {
            var node = items.Cast<TreeViewItem>().First(n => (string)n.Tag == name);
            if (path.Count == 0)
            {
                active = cells[name];
                Canvas.Reset(active.Bounds);
                node.IsSelected = true;
                node.BringIntoView();
                Canvas.Fit(location.Bounds);
                return;
            }
            Expand(node);
            node.IsExpanded = true;
            items = node.Items;
        }
    }

    private void TreeSelection(object sender, RoutedPropertyChangedEventArgs<object> e)
    {
        if (e.NewValue is TreeViewItem { Tag: string name } && cells.TryGetValue(name, out var cell) && cell != active)
            SelectCell(cell);
    }

    private void SelectCell(Cell cell)
    {
        active = cell;
        Canvas.Reset(cell.Bounds);
        ReportTitle.Text = "Checks";
        Report.Text = "Compare this cell with another layout or preflight the document for conversion.";
        Locations.Children.Clear();
    }

    private void Inspect(Item? item)
    {
        if (item == null)
        {
            Selection.Text = "Click a shape to see its source cell and instance path.";
            return;
        }
        string text = item.Text != null ? $"\n{item.Text}" : "";
        string local = item.LocalBounds is [var x0, var y0, var x1, var y1]
            ? $"\n\nLocal bounds · DBU\n({x0}, {y0}) → ({x1}, {y1})" : "";
        Selection.Text = $"{item.Kind}   {item.Layer[0]}/{item.Layer[1]}{text}\n" +
            $"{item.Cell} · element {item.Element}\n{item.Path}{local}\n\n" +
            $"Placed bounds · DBU\n({item.Points.Min(p => p[0])}, {item.Points.Min(p => p[1])}) → " +
            $"({item.Points.Max(p => p[0])}, {item.Points.Max(p => p[1])})";
    }

    private void QueueFrame()
    {
        revision++;
        if (busy || closing || smoke) return;
        if (active == null) { Status.Text = "Ready"; return; }
        Scale.Text = $"{Canvas.Snapshot.Scale:G4} DBU/DIP";
        if (!rendering) refresh.Start();
    }

    private Task<Frame> Request(View view)
    {
        // A null filter includes every layer without sending a large allowlist per frame.
        var filter = layers.All(l => l.Shown) ? null : layers.Where(l => l.Shown).Select(l => l.Pair).ToArray();
        return engine.Render(active!.Name, view.Window(), filter, view.Scale);
    }

    // Only one frame may be in flight. On return, discard old results and request the newest view.
    private async void Render(object? sender, EventArgs e)
    {
        refresh.Stop();
        if (busy || closing || rendering || active == null) return;
        var view = Canvas.Snapshot;
        if (view.Width <= 0 || view.Height <= 0) return;
        long stamp = revision;
        rendering = true;
        Status.Text = $"Drawing {active.Name}…";
        try
        {
            var frame = await Request(view);
            if (stamp != revision || closing) return;
            Canvas.Present(frame, view);
            string detail = frame.Truncated ? "   View truncated · zoom in" :
                frame.Items.Any(i => i.Kind == "proxy") ? "   Array outlines · zoom in" : "";
            Status.Text = $"{active.Name}   ·   {frame.Items.Length:N0} visible items{detail}";
            Status.ToolTip = Status.Text;
        }
        catch (Exception error)
        {
            if (!closing && stamp == revision)
            {
                Canvas.ClearFrame();
                Status.ToolTip = Status.Text = error.Message;
            }
        }
        finally
        {
            rendering = false;
            if (!closing && !busy && stamp != revision) refresh.Start();
        }
    }

    private void LayerChanged(object sender, RoutedEventArgs e)
    {
        Canvas.ClearFrame();
        QueueFrame();
    }

    private void Reveal(bool show)
    {
        foreach (var layer in layers) layer.Shown = show;
        Layers.Items.Refresh();
        Canvas.ClearFrame();
        QueueFrame();
    }

    private void ShowAll(object sender, RoutedEventArgs e) => Reveal(true);
    private void ShowNone(object sender, RoutedEventArgs e) => Reveal(false);
    private void ZoomOut(object sender, RoutedEventArgs e) => Canvas.Zoom(1 / 1.5);
    private void ZoomIn(object sender, RoutedEventArgs e) => Canvas.Zoom(1.5);
    private void FitClicked(object sender, RoutedEventArgs e) => Canvas.Fit();
    private void ToggleMeasure(object sender, RoutedEventArgs e)
    {
        Canvas.MeasureTool(MeasureButton.IsChecked == true);
        Canvas.Focus();
    }

    private void OnPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (busy) return;
        if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.O)
            OpenClicked(sender, e);
        else if (active == null || Keyboard.Modifiers.HasFlag(ModifierKeys.Alt)) return;
        else switch (e.Key)
        {
            case Key.OemPlus: case Key.Add: ZoomIn(sender, e); break;
            case Key.OemMinus: case Key.Subtract: ZoomOut(sender, e); break;
            case Key.F: Canvas.Fit(); break;
            case Key.M: case Key.Escape:
                MeasureButton.IsChecked = e.Key != Key.Escape && MeasureButton.IsChecked != true;
                ToggleMeasure(sender, e);
                break;
            default: return;
        }
        e.Handled = true;
    }

    private async void PreflightClicked(object sender, RoutedEventArgs e)
    {
        if (Target.SelectedItem is ComboBoxItem { Tag: string op } item)
        {
            await Run("Checking records…", async () =>
            {
                var result = await engine.Maintenance(op);
                Locations.Children.Clear();
                ReportTitle.Text = $"{item.Content} · Read-only";
                Report.Text = $"All cells · {result.RecordsBefore:N0} → {result.RecordsAfter:N0} records\n" +
                    $"Duplicates removed: {result.RemovedDuplicates:N0}\nVertices removed: {result.RemovedVertices:N0}\n" +
                    $"Compacted runs: {result.CompactedRuns:N0}\n\n" +
                    string.Join("\n", result.Findings.Select(p => $"{p.Key}: {p.Value:N0}")) + "\n\n" +
                    string.Join("\n", result.Examples.Select(e =>
                        e.Cell + (e.Element is int i ? $" #{i}" : "") + " · " + e.Code));
            });
            return;
        }
        string target = Target.SelectedIndex == 0 ? "gds" : "oas";
        await Run("Checking conversion…", async () =>
        {
            var result = await engine.Preflight(target);
            ReportTitle.Text = $"{(target == "gds" ? "GDSII" : "OASIS")} preflight";
            Locations.Children.Clear();
            string summary = result.CanWrite ? "Can encode this document." : "Conversion blocked.";
            Report.Text = summary + $"   {result.Diagnostics.Length:N0} diagnostics\n\n" +
                string.Join("\n\n", result.Diagnostics.Take(50).Select(d => $"{d.Cell} · {d.Field}\n{d.Reason}")) +
                (result.Diagnostics.Length > 50 ? "\nShowing first 50." : "");
        });
    }

    private async void CompareClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || Browse("Compare with layout") is not string file) return;
        await Run("Comparing layouts…", async () =>
        {
            var diff = await engine.Compare(file, active.Name);
            ReportTitle.Text = "Comparison";
            Locations.Children.Clear();
            string Summary(bool match) => match ? "same" : "different";
            var results = new List<string> {
                Path.GetFileName(file),
                $"Geometry · {Summary(diff.GeometryEqual)}",
                $"Records · {Summary(diff.StoredEqual)}",
                $"Library properties · {Summary(!diff.LibraryPropertiesDiffer)}"
            };
            results.AddRange(diff.LayerDifferences.Take(25).Select(row =>
                $"{row.Layer} · {row.DifferingContours} contours"));
            foreach (var row in diff.CellDifferences.Take(25))
            {
                List<string> changes = [];
                if (row.Missing) changes.Add("missing");
                if (row.Texts) changes.Add("labels");
                if (row.Shapes) changes.Add("shapes");
                if (row.Placements) changes.Add("instances");
                if (row.Properties) changes.Add("properties");
                results.Add($"{row.Cell} · {string.Join(", ", changes)}");
            }
            if (diff.CellDifferences.Length > 25 || diff.LayerDifferences.Length > 25)
                results.Add("Showing first 25 of each type.");
            Report.Text = string.Join("\n", results);
            foreach (var location in diff.Locations?.Take(25) ?? [])
            {
                var jump = new Button { Content = new TextBlock { Text = location.Description,
                    TextWrapping = TextWrapping.Wrap }, Margin = new Thickness(0, 6, 0, 0) };
                jump.Click += (_, _) => Jump(location);
                Locations.Children.Add(jump);
            }
        });
    }

    private async Task SmokeTest(string file)
    {
        var doc = await engine.Open(file);
        LoadDocument(file, doc);
        if (active == null || doc.DbuNm <= 0 || layers.Length == 0)
            throw new InvalidDataException("Expected a nonempty layout with a selected top.");
        var view = Canvas.Snapshot;
        var frame = await Request(view);
        if (frame.Items.Length == 0 || frame.Truncated)
            throw new InvalidDataException("Expected an untruncated, nonempty frame.");
        Canvas.Present(frame, view);
        Canvas.UpdateLayout();
        Reveal(false);
        if ((await Request(view)).Items.Length != 0) throw new InvalidDataException("Hidden layers returned items.");
        Reveal(true);
        Canvas.Zoom(2);
        if (Canvas.Snapshot.Scale >= view.Scale) throw new InvalidOperationException("Zoom failed.");
        Canvas.Fit();
        var diff = await engine.Compare(file, active.Name);
        if (!diff.GeometryEqual || !diff.StoredEqual || diff.LibraryPropertiesDiffer)
            throw new InvalidDataException("Self-comparison failed.");
        await engine.Preflight("gds");
        foreach (var op in new[] { "doctor", "repair", "optimize" })
        {
            var preview = await engine.Maintenance(op);
            if (preview.RecordsBefore == 0 || preview.RecordsAfter > preview.RecordsBefore)
                throw new InvalidDataException("Invalid maintenance preview");
        }
    }
}
