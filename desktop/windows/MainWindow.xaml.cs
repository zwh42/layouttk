using Microsoft.Win32;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;

using static Layouttk.Ui;

namespace Layouttk;

public partial class MainWindow : Window
{
    private sealed class LayerRow(Layer layer, Brush color)
    {
        public Brush Color { get; } = color;
        public string Label => $"{layer}   {layer.Name}".TrimEnd();
        public bool Shown { get; set; } = layer.Visible;
        public uint[] Pair => [layer.Number, layer.Datatype];
        public bool Matches(LayerFilter filter) => filter.Matches(layer.Number, layer.Datatype, layer.Name);
    }

    private readonly Engine engine = new();
    private readonly DispatcherTimer refresh = new() { Interval = TimeSpan.FromMilliseconds(28) };
    private Dictionary<string, Cell> cells = [];
    private LayerRow[] layers = [];
    private bool filteringLayers;
    private readonly Dictionary<string, string?> parent = [];
    private Cell? active;
    private long[]? lastArea;
    private Item? label;
    private long revision;
    private bool busy;
    private bool readOnly;
    private bool rendering;
    private bool closing;
    private bool smoke;

    public MainWindow()
    {
        InitializeComponent();
        var work = SystemParameters.WorkArea;
        Width = Math.Clamp(work.Width - 24, MinWidth, Width);
        Height = Math.Clamp(work.Height - 24, MinHeight, Height);
        Canvas.ViewChanged += QueueFrame;
        Canvas.StatusChanged += s => Pointer.Text = s;
        Canvas.SelectionChanged += Inspect;
        Canvas.ClipRequested += ExportSvg;
        Canvas.CommitDraft += AddPolygon;
        Canvas.DraftChanged += UpdateDraft;
        CheckLanguage();
        PhotonicsMenu.IsEnabled = OpenPhotonics.IsEnabled = Engine.Example != null;
        InverterMenu.IsEnabled = OpenInverter.IsEnabled = Engine.Inverter != null;
        refresh.Tick += Render;
    }

    private void LanguageClicked(object sender, RoutedEventArgs e)
    {
        if (sender is MenuItem { Tag: string language })
            SwitchLanguage(language, true);
    }

    private void CheckLanguage()
    {
        UseEnglish.IsChecked = Ui.Current == "en";
        UseChinese.IsChecked = Ui.Current == "zh-CN";
        UseSystem.IsChecked = Ui.Current == "system";
    }

    private void SwitchLanguage(string language, bool save)
    {
        bool saved = Ui.Switch(language, save);
        CheckLanguage();
        if (documentPath.Length > 0)
        {
            DocumentTitle();
            DocumentSummary();
            UpdateLayerButtons();
            DescribeSelection(Canvas.Selection);
            UpdateDraft();
            updateReport?.Invoke();
            if (SvgButton.IsChecked == true)
                Status.Text = T("Drag to export visible layers · Esc to cancel");
            else
                DescribeFrame();
        }
        else Status.Text = T("Ready");
        if (!saved)
            MessageBox.Show(this, T("Could not save this preference. The change applies to this session only."),
                "layouttk", MessageBoxButton.OK, MessageBoxImage.Warning);
    }

    private void DocumentTitle()
    {
        string prefix = readOnly ? T("Selected layers · Read-only · ") : modified ? "* " : "";
        Title = $"{prefix}{Path.GetFileName(documentPath)} — layouttk";
        CopyPanel.Header = modified ? T("Save edited copy… (Ctrl+S)") : T("Save layout copy…");
    }

    private void DocumentSummary()
    {
        CellCount.Text = $"{cells.Count:N0}";
        FileInfo.Text = (readOnly ? T("Selected layers · Read-only\n") : "") +
            $"{Path.GetFileName(documentPath)}\n{dbuNm:G8} nm/DBU\n" +
            F($"Cells {cells.Count:N0}    Layers {layers.Length:N0}");
    }

    private void CountLayers() =>
        LayerCount.Text = $"{layers.Count(l => l.Shown)}/{layers.Length}";

    private void UpdateLayerButtons()
    {
        OnlyLayers.Content = filteringLayers ? T("Only") : T("All");
        HideLayers.Content = filteringLayers ? T("Hide") : T("None");
    }

    // Keep just the summary for language changes, never a second geometry frame.
    private (string Name, int Count, bool Truncated, bool Proxy)? previousFrame;

    private void DescribeFrame()
    {
        if (previousFrame is not { } frame) return;
        string detail = frame.Truncated ? T("   View truncated · zoom in") :
            frame.Proxy ? T("   Array outlines · zoom in") : "";
        Status.Text = F($"{frame.Name}   ·   Visible items {frame.Count:N0}{detail}");
        Status.ToolTip = Status.Text;
    }

    private Action? updateReport;

    private void ShowReport(Action render)
    {
        updateReport = render;
        render();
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
            Filter = T("GDSII and OASIS") + "|*.gds;*.gds2;*.gdsii;*.oas;*.oasis;*.gds.gz;*.gds2.gz;*.gdsii.gz;*.oas.gz;*.oasis.gz|" + T("All files") + "|*.*"
        };
        return picker.ShowDialog(this) == true ? picker.FileName : null;
    }

    private async void OpenClicked(object sender, RoutedEventArgs e)
    {
        if (!busy && Browse(T("Open layout")) is string file) await Open(file);
    }

    private async void OpenLayersClicked(object sender, RoutedEventArgs e)
    {
        if (!busy && Browse(T("Open selected layers")) is string file) await Open(file, selectedLayers: true);
    }

    private async void NewClicked(object sender, RoutedEventArgs e)
    {
        bool created = false;
        await Run(T("Creating layout…"), async () =>
        {
            if (!ConfirmDiscard()) return;
            var next = await engine.NewLayout(modified);
            if (closing) return;
            LoadDocument("Untitled.gds", next);
            created = true;
        });
        if (!created || closing) return;
        PolygonButton.IsChecked = true;
        TogglePolygon(sender, e);
    }

    private void ShowExamples(object sender, RoutedEventArgs e)
    {
        Example.ContextMenu.PlacementTarget = Example;
        Example.ContextMenu.IsOpen = true;
    }

    private async void InverterClicked(object sender, RoutedEventArgs e)
    {
        if (Engine.Inverter is string file) await Open(file, 13);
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
        NewButton.IsEnabled = OpenButton.IsEnabled = Welcome.IsEnabled = Example.IsEnabled = false;
        LocaleMenu.IsEnabled = Workspace.IsEnabled = Analysis.IsEnabled = Tools.IsEnabled = false;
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
            NewButton.IsEnabled = OpenButton.IsEnabled = Welcome.IsEnabled = Example.IsEnabled = Workspace.IsEnabled = true;
            LocaleMenu.IsEnabled = true;
            Analysis.IsEnabled = active != null && !readOnly;
            Tools.IsEnabled = active != null;
            if (!closing) QueueFrame();
        }
    }

    private Task Open(string file, int? selectElement = null, bool selectedLayers = false) => Run(F($"Opening {Path.GetFileName(file)}…"), async () =>
    {
        if (!ConfirmDiscard()) return;
        Document next;
        if (selectedLayers || new System.IO.FileInfo(file).Length > 512L * 1024 * 1024)
        {
            Status.Text = T("Scanning layers…");
            var scan = await engine.ScanLayers(file);
            if (closing) return;
            if (scan.Layers.Length == 0) throw new InvalidDataException(T("No layers to load."));
            var dialog = new LayerChoiceDialog(file, scan) { Owner = this };
            if (dialog.ShowDialog() != true || closing) return;
            Status.Text = T("Opening selected layers…");
            next = await engine.OpenLayers(file, dialog.Selection, scan.Stamp, modified);
        }
        else next = await engine.Open(file, modified);
        if (closing) return;
        LoadDocument(file, next);
        if (!readOnly && active != null && selectElement is int id)
            Canvas.FocusPolygon(active.Name, id);
    });

    private void LoadDocument(string file, Document doc)
    {
        active = null;
        lastArea = null;
        CopyGzip.IsChecked = file.EndsWith(".gz", StringComparison.OrdinalIgnoreCase);
        var ext = Path.GetExtension(CopyGzip.IsChecked == true ? Path.GetFileNameWithoutExtension(file) : file);
        CopyFormat.SelectedIndex = ext.StartsWith(".gds", StringComparison.OrdinalIgnoreCase) ? 0 : 1;
        ExpandGroups.IsChecked = false;
        AnchorText.IsChecked = false;
        readOnly = doc.ReadOnly;
        CopyPanel.Visibility = readOnly ? Visibility.Collapsed : Visibility.Visible;
        CopyPanel.IsExpanded = false;
        PolygonButton.IsEnabled = !readOnly;
        FileInfo.ToolTip = file;
        documentPath = file;
        dbuNm = doc.DbuNm;
        dbuPm = doc.DbuPm;
        editRevision = 0;
        SetHistory(false, false, false);
        Welcome.Visibility = Visibility.Collapsed;
        Workspace.Visibility = Visibility.Visible;
        Workspace.UpdateLayout();
        Canvas.SetDocument(doc);
        SvgButton.IsChecked = MeasureButton.IsChecked = PolygonButton.IsChecked = false;
        Canvas.MeasureTool(false);
        Canvas.ClearFrame();
        Pointer.Text = Scale.Text = "";
        layers = doc.Layers.Select((l, i) => new LayerRow(l, LayoutCanvas.Swatch(l, i))).ToArray();
        LayerQuery.Clear();
        FilterLayers();
        cells = doc.Cells.ToDictionary(c => c.Name);
        // A single definition needs only one row. Give the rest to the layers.
        CellTreeRow.Height = cells.Count == 1 ? GridLength.Auto : new GridLength(1, GridUnitType.Star);
        DocumentSummary();
        previousFrame = null;
        ResetTree(doc.TopCells);
        if (Cells.Items.Count > 0)
        {
            SelectCell(cells[doc.TopCells[0]]);
            ((TreeViewItem)Cells.Items[0]).IsSelected = true;
        }
        else
        {
            ShowReport(() =>
            {
                ReportTitle.Text = T("Empty layout");
                Report.Text = T("The document has no top cells.");
            });
            Locations.Children.Clear();
        }
    }

    private void ResetTree(string[] roots)
    {
        Cells.Items.Clear();
        parent.Clear();
        foreach (string name in roots)
        {
            Cells.Items.Add(Node(name));
            parent.Add(name, null);
        }
        // One route per definition without expanding the instance tree.
        var queue = new Queue<string>(roots);
        while (queue.TryDequeue(out var name))
            foreach (var child in cells[name].Dependencies)
                if (parent.TryAdd(child, name)) queue.Enqueue(child);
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

    private async void LoadMarkers(object sender, RoutedEventArgs e)
    {
        if (busy || active == null) return;
        var dialog = new OpenFileDialog { Title = T("Load KLayout markers"), Filter = T("KLayout report") + "|*.lyrdb" };
        if (dialog.ShowDialog(this) == true) await ReadMarkers(dialog.FileName, 0);
    }

    private Task ReadMarkers(string path, int offset) => Run(T("Reading KLayout markers…"), async () =>
    {
        var page = await engine.Markers(path, offset);
        if (closing) return;
        ShowReport(() =>
        {
            ReportTitle.Text = Path.GetFileName(path);
            Report.Text = F($"{page.Located} located · {page.Unlocated} not located\n") +
                F($"{page.UnmatchedCells} unmatched · {page.UnsupportedValues} unsupported values\n") +
                T("Check the report revision. Locations are cell-local. Layer visibility is preserved.");
        });
        Locations.Children.Clear();
        if (offset > 0 || page.NextOffset != null)
        {
            var pages = new WrapPanel();
            void Add(string title, int target)
            {
                var button = new Button { Margin = new Thickness(0, 6, 6, 0) };
                button.SetBinding(ContentControl.ContentProperty, new System.Windows.Data.Binding("Value") { Source = Ui.Word(title) });
                button.Click += async (_, _) => await ReadMarkers(path, target);
                pages.Children.Add(button);
            }
            if (offset > 0) Add("Previous", Math.Max(0, offset - 128));
            if (page.NextOffset is int next) Add("Next", next);
            Locations.Children.Add(pages);
        }
        foreach (var location in page.Locations) AddLocation(location);
    });

    private void AddLocation(Location location)
    {
        var jump = new Button { Content = new TextBlock { Text = location.Description,
            TextWrapping = TextWrapping.Wrap }, Margin = new Thickness(0, 6, 0, 0) };
        jump.Click += (_, _) => Jump(location);
        Locations.Children.Add(jump);
    }

    private void Jump(Location location)
    {
        if (!LeaveDraft()) return;
        if (active?.Name != location.Cell) lastArea = null;
        active = cells[location.Cell];
        Canvas.Reset(active.Bounds);
        SelectNode(location.Cell);
        Canvas.Fit(location.Bounds);
    }

    private void SelectNode(string cell)
    {
        var path = new Stack<string>();
        for (string? name = cell; name != null; name = parent[name]) path.Push(name);
        var items = Cells.Items;
        while (path.TryPop(out var name))
        {
            var node = items.Cast<TreeViewItem>().First(n => (string)n.Tag == name);
            if (path.Count == 0)
            {
                node.IsSelected = true;
                node.BringIntoView();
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
        {
            if (!LeaveDraft())
            {
                if (e.OldValue is TreeViewItem old) old.IsSelected = true;
                return;
            }
            SelectCell(cell);
        }
    }

    private void SelectCell(Cell cell)
    {
        if (cell.Name != active?.Name) lastArea = null;
        active = cell;
        Canvas.Reset(cell.Bounds);
        ShowReport(() =>
        {
            ReportTitle.Text = readOnly ? T("Selected layers") : T("Checks");
            Report.Text = readOnly ? T("Open the complete file to edit, check or save a layout copy.") :
                T("Compare this cell with another layout or preflight the document for conversion.");
        });
        Locations.Children.Clear();
    }

    private void Inspect(Item? item)
    {
        polygon = !readOnly && item?.Kind == "polygon" ? item : null;
        PolygonActions.Visibility = polygon != null ? Visibility.Visible : Visibility.Collapsed;
        label = !readOnly && item?.Text != null ? item : null;
        EditPanel.Visibility = label != null ? Visibility.Visible : Visibility.Collapsed;
        ChangeLabel.IsChecked = false;
        Replacement.Text = label?.Text ?? "";
        if (label != null) CopyPanel.IsExpanded = true;
        DescribeSelection(item);
    }

    private void DescribeSelection(Item? item)
    {
        if (item == null)
        {
            Selection.Text = readOnly ? T("Click to inspect. Use Ctrl+3 to export an SVG clip.") :
                T("Click to inspect. Press P to draw a polygon or Q to edit the selected polygon.");
            return;
        }
        string text = item.Text != null ? $"\n{item.Text}" : "";
        string local = item.LocalBounds is [var x0, var y0, var x1, var y1]
            ? F($"\n\nLocal bounds · DBU\n({x0}, {y0}) → ({x1}, {y1})") : "";
        string kind = item.Kind switch {
            "polygon" => T("Polygon"), "box" => T("Box"), "path" => T("Path"),
            "proxy" => T("Proxy"), "text" => T("Text"), _ => item.Kind
        };
        string source = readOnly ? item.Cell : F($"{item.Cell} · element {item.Element}");
        if (!readOnly && !string.IsNullOrEmpty(item.Path) && item.Path != item.Cell)
            source += "\n" + item.Path;
        Selection.Text = $"{kind}   {item.Layer[0]}/{item.Layer[1]}{text}\n{source}{local}\n\n" +
            F($"Placed bounds · DBU\n({item.Points.Min(p => p[0])}, {item.Points.Min(p => p[1])}) → ") +
            $"({item.Points.Max(p => p[0])}, {item.Points.Max(p => p[1])})";
        if (Canvas.Overlap > 1) Selection.Text += F($"\n\n{Canvas.Overlap} hits · Space selects next");
    }

    private void QueueFrame()
    {
        revision++;
        if (busy || closing || smoke) return;
        if (active == null) { Status.Text = T("Ready"); return; }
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
        Status.Text = F($"Drawing {active.Name}…");
        try
        {
            var frame = await Request(view);
            if (stamp != revision || closing) return;
            Canvas.Present(frame, view);
            previousFrame = (active.Name, frame.Items.Length, frame.Truncated,
                frame.Items.Any(i => i.Kind == "proxy"));
            DescribeFrame();
        }
        catch (Exception error)
        {
            if (!closing && stamp == revision)
            {
                Canvas.ClearFrame();
                previousFrame = null;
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
        CountLayers();
        Canvas.ClearFrame();
        QueueFrame();
    }

    private void ClearLayerQuery(object sender, RoutedEventArgs e) => LayerQuery.Clear();

    private void LayerSearchChanged(object sender, TextChangedEventArgs e) => FilterLayers();

    private void FilterLayers()
    {
        if (Layers == null) return;
        var filter = new LayerFilter(LayerQuery.Text);
        filteringLayers = filter.Active;
        var matches = filteringLayers ? layers.Where(l => l.Matches(filter)).ToArray() : layers;
        Layers.ItemsSource = matches;
        LayerHint.Visibility = LayerQuery.Text.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        LayerSummary.Visibility = LayerQuery.Text.Length > 0 ? Visibility.Visible : Visibility.Collapsed;
        MatchCount.Text = $"{matches.Length}";
        UpdateLayerButtons();
        CountLayers();
        OnlyLayers.IsEnabled = HideLayers.IsEnabled = matches.Length > 0;
    }

    private void Reveal(bool show)
    {
        if (Layers.ItemsSource is not LayerRow[] matches || matches.Length == 0) return;
        if (show) foreach (var layer in layers) layer.Shown = false;
        foreach (var layer in matches) layer.Shown = show;
        Layers.Items.Refresh();
        CountLayers();
        Canvas.ClearFrame();
        QueueFrame();
        Canvas.Focus();
    }

    private Task ApplyLayers(string? path) => Run(T("Updating layer view…"), async () => {
        var view = await engine.LoadLayers(path);
        layers = view.Layers.Select((l, i) => new LayerRow(l, LayoutCanvas.Swatch(l, i))).ToArray();
        LayerQuery.Clear();
        FilterLayers();
        Canvas.SetColors(view.Layers);
        Canvas.ClearFrame();
        ShowReport(() =>
        {
            ReportTitle.Text = T("Layer view");
            Report.Text = path == null ? T("Default colors and visibility") :
                F($"{Path.GetFileName(path)} · {view.Matched}/{layers.Length} matched · {view.Unused} unused");
        });
        Locations.Children.Clear();
    });

    private async void LoadLayers(object sender, RoutedEventArgs e)
    {
        var picker = new OpenFileDialog { Filter = T("KLayout layer view") + "|*.lyp" };
        if (picker.ShowDialog(this) == true) await ApplyLayers(picker.FileName);
    }

    private async void ResetLayers(object sender, RoutedEventArgs e) => await ApplyLayers(null);

    private async void SaveLayers(object sender, RoutedEventArgs e)
    {
        var picker = new SaveFileDialog { Filter = T("KLayout layer view") + "|*.lyp", DefaultExt = ".lyp",
            FileName = "review.lyp", Title = T("Save new layer view"), OverwritePrompt = false };
        if (picker.ShowDialog(this) != true) return;
        await Run(T("Saving layer view…"), async () => {
            await engine.ExportLayers(picker.FileName, layers.Where(l => l.Shown).Select(l => l.Pair).ToArray());
            ShowReport(() =>
            {
                ReportTitle.Text = T("Saved layer view");
                Report.Text = picker.FileName;
            });
            Locations.Children.Clear();
        });
    }

    private void ShowAll(object sender, RoutedEventArgs e) => Reveal(true);
    private void ShowNone(object sender, RoutedEventArgs e) => Reveal(false);
    private void ZoomOut(object sender, RoutedEventArgs e) => Canvas.Zoom(1 / 1.5);
    private void ZoomIn(object sender, RoutedEventArgs e) => Canvas.Zoom(1.5);
    private void FitClicked(object sender, RoutedEventArgs e) => Canvas.Fit();
    private void ToggleMeasure(object sender, RoutedEventArgs e)
    {
        if (!LeaveDraft()) { MeasureButton.IsChecked = false; return; }
        SvgButton.IsChecked = false;
        Canvas.MeasureTool(MeasureButton.IsChecked == true);
        Canvas.Focus();
    }

    private void ToggleSvg(object sender, RoutedEventArgs e)
    {
        if (!LeaveDraft()) { SvgButton.IsChecked = false; return; }
        MeasureButton.IsChecked = false;
        Canvas.MeasureTool(false, SvgButton.IsChecked == true);
        Canvas.Focus();
        if (SvgButton.IsChecked == true) Status.Text = T("Drag to export visible layers · Esc to cancel");
    }

    private void EnterArea(object sender, RoutedEventArgs e)
    {
        if (active == null || busy) return;
        if (Canvas.DraftCount > 0)
        {
            Status.Text = T("Finish the polygon or press Esc before changing the view.");
            return;
        }
        var dialog = new AreaDialog(active.Name, dbuNm, layers.Count(l => l.Shown),
                                    lastArea ?? Canvas.Snapshot.Window()) { Owner = this };
        if (dialog.ShowDialog() != true || dialog.Area is not long[] area) return;
        lastArea = area;
        if (dialog.ExportRequested) ExportSvg(area);
        else
        {
            LeaveDraft(true);
            MeasureButton.IsChecked = SvgButton.IsChecked = false;
            Canvas.MeasureTool(false);
            Canvas.Fit(area);
            Canvas.Focus();
        }
    }

    private async void Preview3D(object sender, RoutedEventArgs e) => await View3D(false);
    private async void Save3D(object sender, RoutedEventArgs e) => await View3D(true);

    private async Task View3D(bool export)
    {
        if (active == null || busy) return;
        if (Canvas.DraftCount > 0)
        {
            Status.Text = T("Finish this polygon first or press Esc to discard it.");
            return;
        }
        var cell = active.Name;
        var visible = layers.Where(l => l.Shown).Select(l => l.Pair).ToArray();
        if (visible.Length == 0)
        {
            MessageBox.Show(this, T("Select at least one visible layer."), T("3D View"));
            return;
        }
        var window = Canvas.Snapshot.Window();
        if (export)
        {
            var picker = new SaveFileDialog {
                Title = T("Export 3D HTML…"), FileName = "layouttk-3d.html",
                DefaultExt = ".html", Filter = "HTML|*.html", OverwritePrompt = false
            };
            if (picker.ShowDialog(this) != true) return;
            await Run(T("Building 3D view…"), async () => {
                await engine.Export3D(picker.FileName, cell, window, visible);
                ShowReport(() => { ReportTitle.Text = T("Saved 3D HTML"); Report.Text = picker.FileName; });
            });
            return;
        }
        await Run(T("Building 3D view…"), async () => {
            var mesh = await engine.Mesh(cell, window, visible);
            if (closing) return;
            var view = await StackWindow.Create(mesh);
            if (closing) { view.Close(); return; }
            view.Owner = this;
            view.Show();
        });
    }

    private async void ExportSvg(long[] window)
    {
        if (active == null || busy) return;
        lastArea = window;
        var cell = active.Name;
        var visible = layers.Where(l => l.Shown).Select(l => l.Pair).ToArray();
        if (visible.Length == 0)
        {
            MessageBox.Show(this, T("Select at least one visible layer."), T("SVG Clip"));
            return;
        }
        var picker = new SaveFileDialog {
            Title = F($"New SVG · {cell} · {visible.Length} layers"),
            FileName = "clip.svg", DefaultExt = ".svg", Filter = "SVG|*.svg",
            OverwritePrompt = false
        };
        if (picker.ShowDialog(this) != true) return;
        await Run(T("Clipping visible layers…"), async () => {
            var report = await engine.ExportSvg(picker.FileName, cell, window, visible,
                SvgLabels.IsChecked == true, SvgTransparent.IsChecked == true);
            SvgButton.IsChecked = false;
            Canvas.MeasureTool(false);
            ShowReport(() =>
            {
                ReportTitle.Text = T("Saved SVG clip");
                Report.Text = F($"{report.Paths:N0} paths · {report.Labels:N0} labels ({report.HiddenLabels:N0} hidden)\n{picker.FileName}");
            });
        });
    }

    private void OnPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (busy) return;
        if (Keyboard.Modifiers == (ModifierKeys.Control | ModifierKeys.Shift) && e.Key == Key.L)
        {
            OpenLayersClicked(sender, e);
            e.Handled = true;
            return;
        }
        if (Keyboard.FocusedElement is TextBox)
        {
            if (LayerQuery.IsFocused && e.Key == Key.Enter)
            {
                if (filteringLayers) Reveal(true);
                e.Handled = true;
                return;
            }
            if (LayerQuery.IsFocused && e.Key == Key.Escape) LayerQuery.Clear();
            if (e.Key == Key.Escape || (e.Key == Key.Enter && DrawLayer.IsFocused))
            {
                Canvas.Focus();
                e.Handled = true;
            }
            return;
        }
        if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.N)
            NewClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.O)
            OpenClicked(sender, e);
        else if (active == null || Keyboard.Modifiers.HasFlag(ModifierKeys.Alt)) return;
        else if (!readOnly && PolygonKey(sender, e)) { e.Handled = true; return; }
        else switch (e.Key)
        {
            case Key.OemPlus: case Key.Add: ZoomIn(sender, e); break;
            case Key.OemMinus: case Key.Subtract: ZoomOut(sender, e); break;
            case Key.F: Canvas.Fit(); break;
            case Key.J when Keyboard.Modifiers == ModifierKeys.Control: EnterArea(sender, e); break;
            case Key.D4 when Keyboard.Modifiers == ModifierKeys.Control: Preview3D(sender, e); break;
            case Key.D3 when Keyboard.Modifiers == ModifierKeys.Control:
                SvgButton.IsChecked = SvgButton.IsChecked != true;
                ToggleSvg(sender, e);
                break;
            case Key.M: case Key.Escape:
                MeasureButton.IsChecked = e.Key != Key.Escape && MeasureButton.IsChecked != true;
                ToggleMeasure(sender, e);
                break;
            default: return;
        }
        e.Handled = true;
    }

    private async void SaveCopy(object sender, RoutedEventArgs e)
    {
        if (readOnly || active == null || busy || !LeaveDraft()) return;
        string target = CopyFormat.SelectedIndex == 0 ? "gds" : "oas";
        string suffix = "." + target + (CopyGzip.IsChecked == true ? ".gz" : "");
        int? expansion = target == "gds" && ExpandGroups.IsChecked == true ? 100_000 : null;
        bool anchors = target == "oas" && AnchorText.IsChecked == true;
        LabelEdit? edit = label?.Text != null && ChangeLabel.IsChecked == true
            ? new LabelEdit(label.Cell, label.Element, label.Text, Replacement.Text) : null;
        await Run(T("Checking conversion…"), async () => {
            var preview = await engine.Preflight(target, expansion, edit, anchors);
            Locations.Children.Clear();
            string Summary(bool includeEdits)
            {
                string text = preview.Expansion is Expansion counts
                    ? F($"{counts.EmittedRecords:N0} replacement records · {counts.PreservedArrays:N0} arrays kept\n") : "";
                if (preview.TextChanges is { ChangedLabels: > 0 } changes)
                    text += F($"Discarding GDSII text styles and transforms on {changes.ChangedLabels:N0} labels.\n");
                if (!includeEdits) return text;
                if (edit != null) text += F($"{edit.Cell} #{edit.Element} · all instances\n{edit.Expected} → {edit.Text}\n");
                if (preview.Diagnostics.Length > 0) text += F($"{preview.Diagnostics.Length} warnings. Review Checks.\n");
                return text;
            }
            ShowReport(() =>
            {
                ReportTitle.Text = preview.CanWrite ? T("Can encode") : T("Conversion blocked");
                Report.Text = Summary(false) + string.Join("\n", preview.Diagnostics.Take(50)
                    .Select(d => $"{d.Cell} · {d.Field}\n{d.Reason}"));
            });
            if (!preview.CanWrite) return;
            string summary = Summary(true);
            if (summary.Length > 0 && MessageBox.Show(this, summary + T("\nSave a new copy of all cells?"),
                T("Layout copy"), MessageBoxButton.OKCancel, MessageBoxImage.Information) != MessageBoxResult.OK) return;
            var picker = new SaveFileDialog {
                Title = T("New layout copy · all cells and layers"), OverwritePrompt = false,
                FileName = "layout-copy" + suffix, DefaultExt = suffix, Filter = T("Layout") + $"|*{suffix}"
            };
            if (picker.ShowDialog(this) != true) return;
            if (!picker.FileName.EndsWith(suffix, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException(T("Choose a new filename ending in ") + suffix);
            await engine.ExportCopy(picker.FileName, expansion, edit, anchors);
            if (edit == null) SetHistory(false, UndoButton.IsEnabled, RedoButton.IsEnabled);
            ShowReport(() =>
            {
                ReportTitle.Text = T("Saved layout copy");
                Report.Text = Summary(true) + picker.FileName;
            });
        });
    }

    private async void PreflightClicked(object sender, RoutedEventArgs e)
    {
        if (Target.SelectedItem is ComboBoxItem { Tag: string op } item)
        {
            await Run(T("Checking records…"), async () =>
            {
                var result = await engine.Maintenance(op);
                Locations.Children.Clear();
                ShowReport(() =>
                {
                    ReportTitle.Text = F($"{item.Content} · Read-only");
                    Report.Text = F($"All cells · {result.RecordsBefore:N0} → {result.RecordsAfter:N0} records\n") +
                        F($"Duplicates removed: {result.RemovedDuplicates:N0}\nVertices removed: {result.RemovedVertices:N0}\n") +
                        F($"Compacted runs: {result.CompactedRuns:N0}\n\n") +
                        string.Join("\n", result.Findings.Select(p => $"{p.Key}: {p.Value:N0}")) + "\n\n" +
                        string.Join("\n", result.Examples.Select(e =>
                            e.Cell + (e.Element is int i ? $" #{i}" : "") + " · " + e.Code));
                });
            });
            return;
        }
        string target = Target.SelectedIndex == 0 ? "gds" : "oas";
        await Run(T("Checking conversion…"), async () =>
        {
            var result = await engine.Preflight(target);
            Locations.Children.Clear();
            ShowReport(() =>
            {
                ReportTitle.Text = F($"{(target == "gds" ? "GDSII" : "OASIS")} preflight");
                string summary = result.CanWrite ? T("Can encode this document.") : T("Conversion blocked.");
                Report.Text = summary + F($"   {result.Diagnostics.Length:N0} diagnostics\n\n") +
                    string.Join("\n\n", result.Diagnostics.Take(50).Select(d => $"{d.Cell} · {d.Field}\n{d.Reason}")) +
                    (result.Diagnostics.Length > 50 ? T("\nShowing first 50.") : "");
            });
        });
    }

    private async void CompareClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || Browse(T("Compare with layout")) is not string file) return;
        await Run(T("Comparing layouts…"), async () =>
        {
            var diff = await engine.Compare(file, active.Name);
            Locations.Children.Clear();
            ShowReport(() =>
            {
                ReportTitle.Text = T("Comparison");
                string Summary(bool match) => match ? T("same") : T("different");
                var results = new List<string> {
                    Path.GetFileName(file),
                    F($"Geometry · {Summary(diff.GeometryEqual)}"),
                    F($"Records · {Summary(diff.StoredEqual)}"),
                    F($"Library properties · {Summary(!diff.LibraryPropertiesDiffer)}")
                };
                results.AddRange(diff.LayerDifferences.Take(25).Select(row =>
                    F($"{row.Layer} · {row.DifferingContours} contours")));
                foreach (var row in diff.CellDifferences.Take(25))
                {
                    List<string> changes = [];
                    if (row.Missing) changes.Add(T("missing"));
                    if (row.Texts) changes.Add(T("labels"));
                    if (row.Shapes) changes.Add(T("shapes"));
                    if (row.Placements) changes.Add(T("instances"));
                    if (row.Properties) changes.Add(T("properties"));
                    results.Add($"{row.Cell} · {string.Join(", ", changes)}");
                }
                if (diff.CellDifferences.Length > 25 || diff.LayerDifferences.Length > 25)
                    results.Add(T("Showing first 25 of each type."));
                Report.Text = string.Join("\n", results);
            });
            foreach (var location in diff.Locations?.Take(25) ?? []) AddLocation(location);
        });
    }

    private async Task SmokeTest(string file)
    {
        SmokeLanguage("start");
        var doc = await engine.Open(file);
        LoadDocument(file, doc);
        if (active == null || doc.DbuNm <= 0 || layers.Length == 0)
            throw new InvalidDataException("Expected a nonempty layout with a selected top.");
        var view = Canvas.Snapshot;
        var frame = await Request(view);
        var exact = new AreaDialog(active.Name, dbuNm, layers.Length, view.Window());
        if (exact.Area == null || !exact.Area.SequenceEqual(view.Window()))
            throw new InvalidDataException("Area dialog did not preserve the view bounds.");
        exact.Smoke();
        exact.Close();
        if (frame.Items.Length == 0 || frame.Truncated)
            throw new InvalidDataException("Expected an untruncated, nonempty frame.");
        bool inverter = active.Name == "sky130_fd_sc_hd__inv_1";
        if (inverter) Canvas.FocusPolygon(active.Name, 13);
        Canvas.Present(frame, view);
        Canvas.UpdateLayout();
        if (inverter && (polygon?.Element != 13 || polygon.Layer is not [65, 20]))
            throw new InvalidDataException("Inverter example failed to select the active polygon.");
        previousFrame = (active.Name, frame.Items.Length, frame.Truncated, false);
        // This path bypasses Run, which normally restores the command bar.
        Analysis.IsEnabled = !readOnly;
        Tools.IsEnabled = true;
        SmokeLanguage("document");
        if (inverter)
            CaptureVertices(await engine.Polygon(active.Name, 13), false);
        await SmokePolygons(view);
        if (active.Name == "EBeam_LukasChrostowski_MZI") await SmokeOccurrence(view);
        LayerQuery.Text = "4294967296/4";
        Reveal(true);
        if (layers.Any(l => !l.Shown)) throw new InvalidDataException("Empty filter changed the drawing.");
        var wanted = layers.Take(3).Select(l => string.Join("/", l.Pair)).ToArray();
        LayerQuery.Text = string.Join("， ", wanted);
        SmokeLanguage();
        int expected = wanted.Length;
        if (Layers.Items.Count != expected || layers.Any(l => !l.Shown))
            throw new InvalidDataException("Filtering changed visibility or matched the wrong pairs.");
        Reveal(true);
        LayerQuery.Clear();
        if (layers.Count(l => l.Shown) != expected || Layers.Items.Count != layers.Length)
            throw new InvalidDataException("Clearing search must keep the isolated layers.");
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
        var box = view.ClipWindow(new Point(view.Width, view.Height), new Point(0, 0));
        if (box == null || !view.Window().SequenceEqual(box)) throw new InvalidDataException("Bad SVG window.");
        var fractional = new View(new World(0, 0), 2.5, 240, 180);
        if (fractional.ClipWindow(new Point(50.2, 5.4), new Point(200.8, 67.2)) is not [-175, 57, 202, 212] ||
            fractional.ClipWindow(new Point(200.8000001, 67.2000001), new Point(50.2, 5.4)) is not [-175, 56, 203, 212])
            throw new InvalidDataException("Lost a grid edge at fractional zoom.");
        var profile = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.lyp");
        try
        {
            await engine.ExportLayers(profile, [layers[0].Pair]);
            var loaded = await engine.LoadLayers(profile);
            if (loaded.Layers.Count(l => l.Visible) != 1 || loaded.Matched != layers.Length)
                throw new InvalidDataException("Layer view visibility failed.");
            await engine.LoadLayers(null);
        }
        finally { File.Delete(profile); }
        var svg = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.svg");
        try
        {
            var clip = await engine.ExportSvg(svg, active.Name, box, layers.Select(l => l.Pair).ToArray());
            if (clip.Paths == 0 || clip.SizeBytes != new FileInfo(svg).Length)
                throw new InvalidDataException("SVG export failed.");
        }
        finally { File.Delete(svg); }
        var html = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.html");
        try
        {
            var scene = await engine.Export3D(html, active.Name, box, layers.Select(l => l.Pair).ToArray());
            if (scene.Triangles == 0 || !scene.Window.SequenceEqual(box) || scene.SizeBytes != new FileInfo(html).Length)
                throw new InvalidDataException("3D export failed.");
            var mesh = await engine.Mesh(active.Name, box, layers.Select(l => l.Pair).ToArray());
            if (mesh.Triangles != scene.Triangles || mesh.Shapes != scene.Shapes ||
                !mesh.Window.SequenceEqual(box) || mesh.ByteLength != mesh.Data.Length)
                throw new InvalidDataException("3D mesh disagrees with export");
            var viewer = await StackWindow.Create(mesh);
            viewer.SmokeTest();
            CaptureSheet(viewer, "stack-3d");
        }
        finally { File.Delete(html); }
        var copy = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.gds.gz");
        try
        {
            var preflight = await engine.Preflight("gds", 100_000);
            if (!preflight.CanWrite) throw new InvalidDataException("Cannot export GDSII.");
            await engine.ExportCopy(copy, 100_000);
            if (!(await engine.Compare(copy, active.Name)).GeometryEqual)
                throw new InvalidDataException("Converted copy differs.");
        }
        finally { File.Delete(copy); }
        if (Path.GetFileName(file) == "sky130-inv.gds")
        {
            var output = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.oas");
            try
            {
                var strict = await engine.Preflight("oas");
                var anchors = await engine.Preflight("oas", anchors: true);
                if (strict.CanWrite || !anchors.CanWrite || anchors.TextChanges?.ChangedLabels != 8)
                    throw new InvalidDataException("Text style preflight failed.");
                await engine.ExportCopy(output, anchors: true);
                if (!(await engine.Compare(output, active.Name)).GeometryEqual)
                    throw new InvalidDataException("Anchor-only copy changed geometry.");
            }
            finally { File.Delete(output); }
        }
        foreach (var op in new[] { "doctor", "repair", "optimize" })
        {
            var preview = await engine.Maintenance(op);
            if (preview.RecordsBefore == 0 || preview.RecordsAfter > preview.RecordsBefore)
                throw new InvalidDataException("Invalid maintenance preview");
        }
        var scan = await engine.ScanLayers(file);
        if (scan.Cells != doc.Cells.Length || scan.Layers.Length != doc.Layers.Length)
            throw new InvalidDataException("Layer scan did not match the complete document.");
        var choose = new LayerChoiceDialog(file, scan);
        choose.Smoke(inverter ? "65/20" : "1/0, 1/10 1/99", inverter ? 1 : 3);
        var pairs = choose.Selection;
        choose.Close();
        var reference = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.svg");
        var subset = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.svg");
        try
        {
            await engine.ExportSvg(reference, active.Name, box, pairs);
            var filtered = await engine.OpenLayers(file, pairs, scan.Stamp);
            LoadDocument(file, filtered);
            if (!readOnly || active == null || layers.Length != pairs.Length || PolygonButton.IsEnabled ||
                CopyPanel.Visibility != Visibility.Collapsed)
                throw new InvalidDataException("Expected a read-only view of the selected layers.");
            SmokeLanguage();
            await engine.ExportSvg(subset, active.Name, box, pairs);
            if (!File.ReadAllBytes(reference).SequenceEqual(File.ReadAllBytes(subset)))
                throw new InvalidDataException("Partial and full SVG differ.");
        }
        finally { File.Delete(reference); File.Delete(subset); }

        var blank = await engine.NewLayout(false);
        LoadDocument("Untitled.gds", blank);
        if (active?.Name != "TOP" || layers.Length != 0 || dbuPm != 1000)
            throw new InvalidDataException("Incorrect empty document.");
        PolygonButton.IsChecked = true;
        TogglePolygon(this, new RoutedEventArgs());
        if (DrawLayer.Text != "1/0") throw new InvalidDataException("Wrong initial layer");
        LeaveDraft(true);
        await SmokePolygons(Canvas.Snapshot);
        var markers = Path.Combine(Path.GetTempPath(), $"{Guid.NewGuid()}.lyrdb");
        try
        {
            await File.WriteAllTextAsync(markers, "<report-database><top-cell>TOP</top-cell><items><item>" +
                "<cell>TOP</cell><values><value>edge: (-0.02,0;0.04,0)</value></values></item></items></report-database>");
            var page = await engine.Markers(markers, 0);
            if (page.Located != 1 || !page.Locations[0].Bounds.SequenceEqual(new long[] { -20, 0, 40, 0 }))
                throw new InvalidDataException("Marker coordinates are not in cell DBU.");
            AddLocation(page.Locations[0]);
            Jump(page.Locations[0]);
            if (Canvas.Snapshot.Center.X != 10) throw new InvalidDataException("Marker jump did not focus the edge.");
        }
        finally { File.Delete(markers); }
    }
}
