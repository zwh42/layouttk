using Microsoft.Win32;
using System.ComponentModel;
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
        public Brush Color { get; set; } = color;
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
    private Document? document;
    private Item? selected;
    private string sourcePath = "";
    private string DisplayName => sourcePath.Length == 0 ? "Untitled" : Path.GetFileName(sourcePath);
    private ulong? copiedRevision;
    private string? copiedPath;
    private bool Pending => document is { Dirty: true } && document.Revision != copiedRevision;
    private long revision;
    private bool busy;
    private bool rendering;
    private bool closing;
    private bool smoke;

    public MainWindow()
    {
        InitializeComponent();
        CellSearch.TextChanged += FilterCells;
        LayerSearch.TextChanged += FilterLayers;
        Canvas.ViewChanged += QueueFrame;
        Canvas.StatusChanged += s => Pointer.Text = s;
        Canvas.SelectionChanged += Inspect;
        Canvas.ReshapeRequested += CommitHandles;
        Canvas.HandlesChanged += HandlesChanged;
        Canvas.CanStartDrawing = () => DrawingParameters() != null;
        Canvas.TranslateRequested += async offset => await TranslateSelection(offset);
        Canvas.DrawRequested += async (kind, points) => await Draw(kind, points);
        Canvas.DraftError += text => Status.Text = text;
        foreach (var input in new[] { GridStep, PathWidth, LayerNumber, Datatype })
            input.TextChanged += (_, _) => RefreshSettings();
        RefreshSettings();
        Example.Visibility = Engine.Example == null ? Visibility.Collapsed : Visibility.Visible;
        refresh.Tick += Render;
        Appearance.SelectionChanged += (_, _) => RefreshAppearance();
    }

    private static bool SystemDark()
    {
        var window = SystemColors.WindowColor;
        bool dark = window.R * 299 + window.G * 587 + window.B * 114 < 128000;
        if (SystemParameters.HighContrast) return dark;
        try
        {
            const string key = @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize";
            if (Registry.GetValue(key, "AppsUseLightTheme", null) is int light) return light == 0;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        {
            // Fall back to the system window tone on managed desktops.
        }
        return dark;
    }

    private void RefreshAppearance()
    {
        if (closing) return;
        bool systemDark = SystemDark();
        UpdateChrome(systemDark);
        bool dark = Appearance.SelectedIndex switch { 1 => false, 2 => true, _ => systemDark };
        if (dark == Canvas.IsDark) return;
        Canvas.SetDark(dark);
        for (int i = 0; i < layers.Length; i++) layers[i].Color = Canvas.Swatch(i);
        Layers.Items.Refresh();
    }

    private void PreferencesChanged(object sender, UserPreferenceChangedEventArgs e) =>
        Dispatcher.InvokeAsync(RefreshAppearance);

    private async void OnLoaded(object sender, RoutedEventArgs e)
    {
        SystemEvents.UserPreferenceChanged += PreferencesChanged;
        RefreshAppearance();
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

    private MessageBoxResult ConfirmReplace() => MessageBox.Show(this,
        $"Save changes to {DisplayName} as a new file?\n\nChoose No to discard these edits.",
        "Unsaved changes", MessageBoxButton.YesNoCancel, MessageBoxImage.Warning, MessageBoxResult.Cancel);

    protected override void OnClosing(CancelEventArgs e)
    {
        base.OnClosing(e);
        if (e.Cancel || smoke) return;
        // Never terminate the worker in the middle of a save or an edit.
        if (busy) { e.Cancel = true; return; }
        if (!Pending) return;
        var answer = ConfirmReplace();
        e.Cancel = answer != MessageBoxResult.No;
        if (answer == MessageBoxResult.Yes)
            Dispatcher.InvokeAsync(SaveAndClose);
    }

    private async void SaveAndClose()
    {
        if (await SaveCopy()) Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        closing = true;
        SystemEvents.UserPreferenceChanged -= PreferencesChanged;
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

    private async Task<bool> Run(string label, Func<Task> work)
    {
        if (busy || closing) return false;
        busy = true;
        Commands.IsEnabled = DrawingTools.IsEnabled = Workspace.IsEnabled = Welcome.IsEnabled = false;
        refresh.Stop();
        revision++;
        Status.Text = label;
        try { await work(); return true; }
        catch (Exception error)
        {
            if (smoke) throw;
            if (!closing)
                MessageBox.Show(this, error.Message, "layouttk", MessageBoxButton.OK, MessageBoxImage.Warning);
            return false;
        }
        finally
        {
            busy = false;
            Commands.IsEnabled = Workspace.IsEnabled = Welcome.IsEnabled = true;
            DrawingTools.IsEnabled = Analysis.IsEnabled = Tools.IsEnabled = SaveButton.IsEnabled = active != null;
            if (!closing) QueueFrame();
        }
    }

    private async Task<bool> CanReplace()
    {
        if (busy || closing) return false;
        if (!Pending) return true;
        var answer = ConfirmReplace();
        return answer == MessageBoxResult.No || answer == MessageBoxResult.Yes && await SaveCopy();
    }

    private async void NewClicked(object sender, RoutedEventArgs e)
    {
        if (await CanReplace())
            await Run("Creating layout…", async () => LoadDocument("", await engine.New()));
    }

    private async Task Open(string file)
    {
        if (!await CanReplace()) return;
        await Run($"Opening {Path.GetFileName(file)}…", async () =>
        {
            var next = await engine.Open(file);
            if (!closing) LoadDocument(file, next);
        });
    }

    private void SetRevision(Document doc)
    {
        document = doc;
        UndoButton.IsEnabled = doc.CanUndo;
        RedoButton.IsEnabled = doc.CanRedo;
        Title = $"{(Pending ? "* " : "")}{DisplayName} — layouttk";
        EditStatus.Visibility = Pending || copiedRevision == doc.Revision ? Visibility.Visible : Visibility.Collapsed;
        EditStatus.Text = Pending ? "Unsaved changes" : $"Saved copy · {Path.GetFileName(copiedPath)}";
        EditStatus.ToolTip = Pending ? "Use Save As to write a new file." : copiedPath;
    }

    private async Task<bool> SaveCopy()
    {
        if (busy || closing || document == null) return false;
        var extension = Path.GetExtension(sourcePath).ToLowerInvariant();
        bool gds = extension is ".gds" or ".gds2" or ".gdsii";
        var picker = new SaveFileDialog {
            Title = "Save a new layout copy",
            FileName = sourcePath.Length == 0 ? DisplayName : Path.GetFileNameWithoutExtension(sourcePath) + "-edited",
            Filter = "GDSII (*.gds)|*.gds|OASIS (*.oas)|*.oas",
            FilterIndex = gds ? 1 : 2,
            AddExtension = true, OverwritePrompt = false
        };
        picker.FileOk += (_, args) =>
        {
            if (!File.Exists(picker.FileName) && !Directory.Exists(picker.FileName)) return;
            args.Cancel = true;
            MessageBox.Show("Choose a new file name. Existing layouts cannot be replaced.", "Save As",
                MessageBoxButton.OK, MessageBoxImage.Information);
        };
        return picker.ShowDialog(this) == true && await WriteCopy(picker.FileName);
    }

    private Task<bool> WriteCopy(string path) => Run("Saving a copy…", async () =>
    {
        // The worker creates a new file atomically. The source and undo stack stay open.
        var doc = await engine.SaveAs(path);
        copiedRevision = doc.Revision;
        copiedPath = path;
        SetRevision(doc);
    });

    private async void SaveClicked(object sender, RoutedEventArgs e) => await SaveCopy();

    private Task<bool> Edit(string action, Func<Task<Document>> operation, uint[]? reveal = null,
        int? continueHandles = null) => Run(action, async () =>
    {
        if (active == null) throw new InvalidOperationException("Open a cell to edit.");
        string cell = active.Name;
        var updated = await operation();
        bool hierarchyChanged = document == null || !updated.TopCells.SequenceEqual(document.TopCells) ||
            updated.Cells.Length != cells.Count || updated.Cells.Any(c => !cells.TryGetValue(c.Name, out var prior)
                || !c.Dependencies.SequenceEqual(prior.Dependencies));
        SetRevision(updated);
        // Keep the camera and visibility of surviving layers, even when indices shift.
        RefreshLayers(updated, reveal);
        cells = updated.Cells.ToDictionary(c => c.Name);
        active = cells.GetValueOrDefault(cell) ?? cells[updated.TopCells[0]];
        if (hierarchyChanged)
        {
            RebuildHierarchy(updated);
            SelectNode(active.Name);
        }
        UpdateScope();
        ResetReport();
        if (continueHandles is int element && active.Name == cell && Canvas.HasHandles)
        {
            // Refresh while input is suspended, so a second drag never starts on stale vertices.
            try
            {
                var stored = await engine.Geometry(cell, element);
                var view = Canvas.Snapshot;
                Canvas.RefreshHandles(active.Bounds, stored, await Request(view), view);
            }
            catch
            {
                Canvas.Reset(active.Bounds, fit: false);
                throw;
            }
        }
        else Canvas.Reset(active.Bounds, fit: active.Name != cell);
    });

    private async void UndoClicked(object sender, RoutedEventArgs e)
    {
        if (document?.CanUndo == true) await Edit("Undoing…", engine.Undo);
    }

    private async void RedoClicked(object sender, RoutedEventArgs e)
    {
        if (document?.CanRedo == true) await Edit("Redoing…", engine.Redo);
    }

    private async void MoveClicked(object sender, RoutedEventArgs e)
    {
        if (selected?.InstanceElement is not int element || active == null || document == null ||
            placement is not { Array: false } || !Canvas.HasCurrentFrame) return;
        string cell = active.Name;
        var dialog = new EditDialog(cell, element, document.DbuNm) { Owner = this };
        if (dialog.ShowDialog() == true)
            await Edit("Moving instance…", () => engine.Move(cell, element, dialog.OffsetX, dialog.OffsetY));
    }

    private async void LabelClicked(object sender, RoutedEventArgs e)
    {
        if (selected is not { Kind: "text", Text: string original } item || document == null) return;
        var dialog = new EditDialog(item.Cell, item.Element, document.DbuNm, original) { Owner = this };
        if (dialog.ShowDialog() == true)
            await Edit("Editing label…", () => engine.SetText(item.Cell, item.Element, dialog.LabelText));
    }

    private void LoadDocument(string file, Document doc)
    {
        active = null;
        navigation.Clear();
        CurrentCell.Text = "";
        sourcePath = file;
        copiedRevision = null;
        copiedPath = null;
        SetRevision(doc);
        FileInfo.ToolTip = file.Length == 0 ? "New layout" : file;
        Welcome.Visibility = Visibility.Collapsed;
        Workspace.Visibility = DrawingTools.Visibility = Visibility.Visible;
        Workspace.UpdateLayout();
        SetTool(Mode.Select);
        Canvas.ClearFrame();
        Pointer.Text = Scale.Text = "";
        layers = [];
        savedMask = null;
        RestoreMask.Visibility = Visibility.Collapsed;
        CellSearch.Clear();
        LayerSearch.Clear();
        SelectionTab.IsSelected = true;
        RefreshLayers(doc);
        SetLayer(layers.FirstOrDefault()?.Pair ?? [1, 0]);
        cells = doc.Cells.ToDictionary(c => c.Name);
        RebuildHierarchy(doc);
        UpdateScope();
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

    private void RebuildHierarchy(Document doc)
    {
        CellSearch.Clear();
        CellCount.Text = $"{cells.Count:N0}";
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
        CellSearch.Clear();
        if (active != null && active.Name != location.Cell) navigation.Push(active.Name);
        active = cells[location.Cell];
        UpdateScope();
        Canvas.Reset(active.Bounds);
        SelectNode(active.Name);
        Canvas.Fit(location.Bounds);
    }

    private void TreeSelection(object sender, RoutedPropertyChangedEventArgs<object> e)
    {
        if (e.NewValue is TreeViewItem { Tag: string name } && cells.TryGetValue(name, out var cell) && cell != active)
            SelectCell(cell);
    }

    private void SelectCell(Cell cell, bool remember = true)
    {
        if (remember && active != null && active.Name != cell.Name) navigation.Push(active.Name);
        active = cell;
        UpdateScope();
        Canvas.Reset(cell.Bounds);
        ResetReport();
    }

    private void ResetReport()
    {
        ReportTitle.Text = "Results";
        Report.Text = "Inspect the active layer, compare the cell or preflight the full document.";
        Locations.Children.Clear();
    }

    private void Inspect(Item? item)
    {
        if (!busy && item != null && (selected == null || item.Cell != selected.Cell ||
            item.Element != selected.Element || item.Path != selected.Path)) SelectionTab.IsSelected = true;
        selected = item;
        InspectGeometry(item);
        InspectInstance(item);
        LabelButton.Visibility = item is { Kind: "text", Text: not null }
            ? Visibility.Visible : Visibility.Collapsed;
        if (item == null)
        {
            Selection.Text = "Click a shape to inspect it. Use Shift+click or Marquee to select multiple shapes.";
            return;
        }
        var selectedItems = Canvas.Selection;
        if (selectedItems.Length > 2)
        {
            int count = selectedItems.Select(i => (i.Layer[0], i.Layer[1])).Distinct().Count();
            Selection.Text = $"{selectedItems.Length:N0} shapes · {count:N0} layer{(count == 1 ? "" : "s")}\n" +
                $"{item.Cell} · all instances\n" + string.Join(", ", selectedItems.Take(8).Select(i => $"#{i.Element}")) +
                (selectedItems.Length > 8 ? "…" : "");
            return;
        }
        if (Canvas.Secondary is Item other)
        {
            static string Summary(Item i) => $"{i.Kind}   {i.Layer[0]}/{i.Layer[1]} · #{i.Element}";
            Selection.Text = $"A   {Summary(item)}\nB   {Summary(other)}\n{item.Cell} · all instances";
            return;
        }
        string text = item.Text != null ? $"\n{item.Text}" : "";
        string local = item.LocalBounds is [var x0, var y0, var x1, var y1]
            ? $"\n\nLocal bounds · DBU\n({x0}, {y0}) → ({x1}, {y1})" : "";
        Selection.Text = $"{(item.Editable ? "A   " : "")}{item.Kind}   {item.Layer[0]}/{item.Layer[1]}{text}\n" +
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
            if (frame.SnapTruncated && Canvas.SmartSnap) detail += "   Snap targets limited · zoom in";
            Status.Text = Canvas.HasHandles ? $"Drag a handle · Escape cancels{detail}" :
                $"{frame.Items.Length:N0} visible items{detail}";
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
        savedMask = null;
        RestoreMask.Visibility = Visibility.Collapsed;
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
    private void OnPreviewKeyDown(object sender, KeyEventArgs e)
    {
        if (busy) return;
        if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.O)
            OpenClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.N)
            NewClicked(sender, e);
        else if (active == null) return;
        else if (Keyboard.Modifiers == (ModifierKeys.Control | ModifierKeys.Shift) && e.Key == Key.S)
            SaveClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Alt && (e.SystemKey == Key.Left || e.Key == Key.Left))
            BackClicked(sender, e);
        else if (Keyboard.Modifiers == (ModifierKeys.Control | ModifierKeys.Shift) && e.Key == Key.N)
            NewCellClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.I)
            PlaceClicked(sender, e);
        else if (Keyboard.Modifiers == (ModifierKeys.Control | ModifierKeys.Shift) && e.Key == Key.D)
            DrcClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.F)
            FindCell(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.L)
            FindLayer(sender, e);
        else if (Keyboard.FocusedElement is TextBox input)
        {
            if (input == CellSearch && e.Key == Key.Enter && CellMatches.Items.Count > 0)
            {
                CellMatches.SelectedIndex = 0;
                Canvas.Focus();
                e.Handled = true;
                return;
            }
            if (e.Key == Key.Escape && (input == CellSearch || input == LayerSearch)) input.Clear();
            if (e.Key is not (Key.Enter or Key.Escape)) return;
            if (e.Key == Key.Escape) SetTool(Mode.Select);
            else Canvas.Focus();
        }
        else if (Keyboard.FocusedElement is ComboBox { IsDropDownOpen: true }) return;
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.D)
            DuplicateClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.Z)
            UndoClicked(sender, e);
        else if (Keyboard.Modifiers == ModifierKeys.Control && e.Key == Key.Y)
            RedoClicked(sender, e);
        else if (Keyboard.Modifiers.HasFlag(ModifierKeys.Alt) || Keyboard.Modifiers.HasFlag(ModifierKeys.Control)) return;
        else switch (e.Key)
        {
            case Key.OemPlus: case Key.Add: ZoomIn(sender, e); break;
            case Key.OemMinus: case Key.Subtract: ZoomOut(sender, e); break;
            case Key.F: Canvas.Fit(); break;
            case Key.M: SetTool(Canvas.Tool == Mode.Measure ? Mode.Select : Mode.Measure); break;
            case Key.V: case Key.Escape: SetTool(Mode.Select); break;
            case Key.H: SetTool(Mode.Pan); break;
            case Key.B: SetTool(Mode.Marquee); break;
            case Key.S:
                if (e.IsRepeat) return;
                SmartSnap.IsChecked = SmartSnap.IsChecked != true;
                SnapClicked(sender, e);
                break;
            case Key.E:
                if (e.IsRepeat) return;
                HandlesClicked(sender, e);
                break;
            case Key.R: SetTool(Mode.Rectangle); break;
            case Key.P: SetTool(Mode.Polygon); break;
            case Key.L: SetTool(Mode.Path); break;
            case Key.Delete:
                if (Canvas.Tool is not (Mode.Select or Mode.Marquee) || e.IsRepeat) return;
                if (Canvas.HasHandles) Canvas.DeleteHandle();
                else DeleteClicked(sender, e);
                break;
            default: return;
        }
        e.Handled = true;
    }

    private async void PreflightClicked(object sender, RoutedEventArgs e)
    {
        if (sender is MenuItem { Tag: string index }) Target.SelectedIndex = int.Parse(index);
        string target = Target.SelectedIndex == 0 ? "gds" : "oas";
        await Run("Checking conversion…", async () =>
        {
            var result = await engine.Preflight(target);
            ShowChecks();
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
            ShowChecks();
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
        SmokeAppearance(frame, view);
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
        if (frame.Items.FirstOrDefault(i => i.Kind == "text") is Item label)
            await SmokeEdit(file, active.Name, label);
        await SmokeDrawing();
    }

    private void SmokeAppearance(Frame frame, View view)
    {
        var first = frame.Items.FirstOrDefault(i => i.Kind == "text") ?? frame.Items.First(i => i.Points.Length > 0);
        var point = view.Screen(new World(first.Points[0][0], first.Points[0][1]));
        Canvas.Pick(first.Kind == "text" ? point + new Vector(3, -4) : point);
        var picked = selected ?? throw new InvalidDataException("Shape selection failed.");
        Canvas.Choose(Mode.Measure);
        Canvas.Pick(new Point(25, 25));
        Canvas.Pick(new Point(100, 100));
        Appearance.SelectedIndex = 1;
        var light = Canvas.Swatch(0);
        if (Canvas.IsDark || layers[0].Color != light || picked != selected || !Canvas.HasRuler)
            throw new InvalidDataException("Light appearance lost palette, selection or ruler.");
        Appearance.SelectedIndex = 2;
        if (!Canvas.IsDark || layers[0].Color != Canvas.Swatch(0) || Canvas.Swatch(0).Color == light.Color
            || picked != selected || !Canvas.HasRuler || Canvas.Snapshot != view)
            throw new InvalidDataException("Dark appearance lost palette, selection, ruler or view.");
        Appearance.SelectedIndex = 0;
        Canvas.Choose(Mode.Select);
    }

    private async Task SmokeEdit(string file, string root, Item label)
    {
        var view = Canvas.Snapshot;
        if (layers.FirstOrDefault(l => !l.Pair.SequenceEqual(label.Layer)) is LayerRow hidden)
            hidden.Shown = false;
        var mask = layers.Select(l => l.Shown).ToArray();
        Inspect(label);
        if (LabelButton.Visibility != Visibility.Visible)
            throw new InvalidDataException("The selected TEXT record has no edit command.");
        const string replacement = "LAYOUTTK_TEST";
        await Edit("Renaming…", () => engine.SetText(label.Cell, label.Element, replacement));
        if (!Pending || !UndoButton.IsEnabled || RedoButton.IsEnabled || Canvas.Snapshot != view ||
            !mask.SequenceEqual(layers.Select(l => l.Shown)))
            throw new InvalidDataException("Editing changed the camera, mask or history unexpectedly.");
        var edited = await Request(view);
        if (!edited.Items.Any(i => i.Text == replacement))
            throw new InvalidDataException("Label did not change.");
        var diff = await engine.Compare(file, root);
        if (!diff.GeometryEqual || diff.StoredEqual)
            throw new InvalidDataException("Label-only differences were not reported correctly.");

        if (edited.Items.FirstOrDefault(i => i.Kind == "text" && i.InstanceElement != null)
            is Item { InstanceElement: int index } instance)
        {
            Inspect(instance);
            await instanceRead;
            if (MoveButton.Visibility != Visibility.Visible)
                throw new InvalidDataException("Missing instance move command.");
            await Edit("Moving…", () => engine.Move(root, index, 29, -36));
            var point = (await Request(view)).Items.First(i =>
                i.Path == instance.Path && i.Cell == instance.Cell && i.Element == instance.Element).Points[0];
            if (point[0] != instance.Points[0][0] + 29 || point[1] != instance.Points[0][1] - 36)
                throw new InvalidDataException("Instance displacement was lost.");
            await Edit("Undoing…", engine.Undo);
        }
        var directory = Directory.CreateTempSubdirectory("layouttk-test-");
        try
        {
            var output = Path.Combine(directory.FullName, "layout copy" + Path.GetExtension(file));
            await WriteCopy(output);
            if (Pending || !(await engine.Compare(output, root)).StoredEqual)
                throw new InvalidDataException("Saved copy differs from the current edit.");
            var original = File.ReadAllBytes(output);
            await Edit("Undoing…", engine.Undo);
            if (Pending || !RedoButton.IsEnabled || !(await engine.Compare(file, root)).StoredEqual)
                throw new InvalidDataException("Undo failed to restore the original records.");
            try
            {
                await engine.SaveAs(output);
                throw new InvalidOperationException("Existing output was accepted.");
            }
            catch (InvalidDataException) { /* Expected refusal from the worker. */ }
            if (!original.SequenceEqual(File.ReadAllBytes(output)))
                throw new InvalidDataException("The engine changed an existing file.");
            await Edit("Redoing…", engine.Redo);
            if (Pending || !(await engine.Compare(output, root)).StoredEqual)
                throw new InvalidDataException("Redo did not restore the saved revision.");
        }
        finally { directory.Delete(true); }
    }
}
