using System.Windows;

namespace Layouttk;

public partial class MainWindow
{
    private Task handleCommit = Task.CompletedTask;
    private Task instanceRead = Task.CompletedTask;
    private (string Cell, int Element)? instanceKey;
    private Placement? placement;
    private long instanceRequest;
    private readonly Stack<string> navigation = new();

    private void SnapClicked(object sender, RoutedEventArgs e)
    {
        Canvas.SmartSnap = SmartSnap.IsChecked == true;
        Status.Text = Canvas.SmartSnap
            ? "Smart snap · vertices and midpoints within 9 DIPs. Hold Alt for grid only."
            : "Grid snap only · press S for vertices and midpoints.";
        Canvas.Focus();
    }

    private void HandlesChanged(bool enabled)
    {
        HandlesTitle.Text = enabled ? "Finish editing" : "Edit on canvas";
        HandlesHelp.Visibility = enabled ? Visibility.Visible : Visibility.Collapsed;
        ShapeActions.Visibility = enabled || !ShapeActions.IsEnabled ? Visibility.Collapsed : Visibility.Visible;
        if (enabled) HandlesButton.BringIntoView();
    }

    private async void HandlesClicked(object sender, RoutedEventArgs e)
    {
        if (Canvas.HasHandles) { SetTool(Mode.Select); return; }
        if (active == null || EditableSelection() is not [var element])
        {
            Status.Text = "Select one local polygon or path to edit its vertices.";
            return;
        }
        string cell = active.Name;
        SetTool(Mode.Select);
        StoredGeometry? stored = null;
        await Run("Reading stored vertices…", async () => stored = await engine.Geometry(cell, element));
        if (!closing && stored != null && !Canvas.SetupHandles(cell, element, stored))
            Status.Text = "Select one local shape in the current view.";
        Canvas.Focus();
    }

    private void CommitHandles(string cell, int element, long[][] points, long? width)
    {
        if (active?.Name != cell || EditableSelection() is not [var current] || current != element) return;
        handleCommit = ApplyHandleEdit(cell, element, points, width);
    }

    private async Task ApplyHandleEdit(string cell, int element, long[][] points, long? width)
    {
        if (await Edit("Updating vertices…", () => engine.Reshape(cell, element, points, width),
            continueHandles: element) && Canvas.HasCurrentFrame && Canvas.HasHandles)
        {
            // The edit already requested a fresh frame. Avoid a second identical render.
            refresh.Stop();
            Status.Text = "Drag another handle · Escape finishes editing";
        }
        Canvas.Focus();
    }

    // Metadata is fetched once for a new direct reference. A reply for an earlier selection
    // cannot overwrite the inspector for a later selection, even at the same record index.
    private void InspectInstance(Item? item)
    {
        (string Cell, int Element)? key = item?.InstanceElement is int index && active != null
            ? (active.Name, index) : null;
        if (key == instanceKey) return;
        long token = ++instanceRequest;
        instanceKey = key;
        placement = null;
        InstancePanel.Visibility = key.HasValue ? Visibility.Visible : Visibility.Collapsed;
        MoveButton.Visibility = EditRingButton.Visibility = Visibility.Collapsed;
        InstanceButton.Visibility = RemoveButton.Visibility = EnterButton.Visibility = Visibility.Collapsed;
        if (key is not { } address) return;
        InstanceInfo.Text = $"Reading {address.Cell} · #{address.Element}…";
        instanceRead = ReadInstance(address.Cell, address.Element, token);
    }

    private async Task ReadInstance(string cell, int element, long token)
    {
        try
        {
            var info = await engine.Instance(cell, element);
            if (token != instanceRequest || closing) return;
            placement = info;
            InstanceInfo.Text = $"{cell} · #{element} → {info.Target}\n" +
                $"Origin ({info.Origin[0]}, {info.Origin[1]}) DBU\n" +
                $"{info.Angle:G8}° CCW · {info.Magnification:G8}×" + (info.Mirror ? " · mirrored X" : "") +
                (info.Array ? "\nArray · placement read-only" : "") +
                (info.Pcell is { } p ? $"\nRing · R {p.Radius} · W {p.Width} DBU" : "");
            EnterButton.Visibility = Visibility.Visible;
            if (!info.Array)
            {
                MoveButton.Visibility = InstanceButton.Visibility = RemoveButton.Visibility = Visibility.Visible;
                if (info.Pcell != null) EditRingButton.Visibility = Visibility.Visible;
            }
        }
        catch (Exception error)
        {
            if (token == instanceRequest && !closing) InstanceInfo.Text = error.Message;
        }
    }

    private void UpdateScope()
    {
        CurrentCell.ToolTip = CurrentCell.Text = active?.Name ?? "";
        EditScope.Text = active == null ? "" : document!.TopCells.Contains(active.Name)
            ? $"Top cell · {active.Name}" : $"Shared definition · {active.Name}\nEdits affect all placements.";
        while (navigation.TryPeek(out string? previous) && (!cells.ContainsKey(previous) || previous == active?.Name))
            navigation.Pop();
        BackButton.IsEnabled = navigation.Count > 0;
        BackButton.ToolTip = navigation.TryPeek(out var name) ? $"Back to {name} (Alt+Left)" : "No previous cell";
    }

    private void NavigateTo(string name, bool remember = true)
    {
        if (!cells.TryGetValue(name, out var target) || active == target) return;
        CellSearch.Clear();
        SelectCell(target, remember);
        SelectNode(name);
        Canvas.Focus();
    }

    private void EnterClicked(object sender, RoutedEventArgs e)
    {
        if (placement is { } info) NavigateTo(info.Target);
    }

    private void BackClicked(object sender, RoutedEventArgs e)
    {
        if (navigation.TryPop(out var name)) NavigateTo(name, remember: false);
    }

    private async void NewCellClicked(object sender, RoutedEventArgs e)
    {
        if (active == null) return;
        var sheet = new ParameterDialog(this, "New Cell", DisplayName,
            "Create a standalone definition on the current DBU grid. Return to the parent and choose Place instance to use it.",
            "Create");
        int suffix = 1;
        while (cells.ContainsKey($"CELL_{suffix}")) suffix++;
        var name = sheet.CellName($"CELL_{suffix}");
        sheet.Check(() => cells.ContainsKey(name()) ? "This cell name is already in use." : null);
        if (sheet.ShowDialog() == true) await CreateCell(name());
    }

    private async Task CreateCell(string name)
    {
        if (await Edit("Creating cell…", () => engine.AddCell(name)))
        {
            NavigateTo(name);
            SetTool(Mode.Select);
        }
    }

    // Prevent direct and indirect self-references in the picker. The engine validates again.
    private string[] PlacementTargets(string cell)
    {
        var parents = cells.Values.SelectMany(c => c.Dependencies.Select(child => (child, c.Name)))
            .ToLookup(edge => edge.child, edge => edge.Name);
        var blocked = new HashSet<string> { cell };
        var queue = new Queue<string>();
        queue.Enqueue(cell);
        while (queue.TryDequeue(out var child))
            foreach (string ancestor in parents[child])
                if (blocked.Add(ancestor)) queue.Enqueue(ancestor);
        return cells.Keys.Where(name => !blocked.Contains(name)).Order(StringComparer.OrdinalIgnoreCase).ToArray();
    }

    private async void PlaceClicked(object sender, RoutedEventArgs e) => await PlaceInstance();

    private async void EditInstanceClicked(object sender, RoutedEventArgs e)
    {
        if (instanceKey is { } key && placement is { Array: false } existing && Canvas.HasCurrentFrame)
            await PlaceInstance(key.Element, existing);
    }

    private async Task PlaceInstance(int? element = null, Placement? existing = null)
    {
        if (active == null) return;
        string cell = active.Name;
        var choices = existing == null ? PlacementTargets(cell) : [existing.Target];
        if (choices.Length == 0)
        {
            MessageBox.Show(this, "Choose File → New Cell to create a definition, then return here to place it. " +
                "A cell cannot reference itself or an ancestor.",
                "Place instance", MessageBoxButton.OK, MessageBoxImage.Information);
            return;
        }
        var sheet = new ParameterDialog(this, existing == null ? "Place instance" : "Edit instance",
            existing == null ? $"Parent · {cell}" : $"{cell} · #{element} → {existing.Target}",
            "The origin is in the displayed parent's DBU. All placements of this parent share the change. " +
            "The target definition stays unchanged." +
            (existing != null ? $" Magnification stays {existing.Magnification:G8}×." : ""),
            existing == null ? "Place" : "Apply");
        var target = existing == null ? sheet.Choice("Target cell", choices) : null;
        var x = sheet.Number("Origin X (DBU)", existing?.Origin[0] ?? 0);
        var y = sheet.Number("Origin Y (DBU)", existing?.Origin[1] ?? 0);
        var angle = sheet.Angle(existing?.Angle ?? 0);
        var mirror = sheet.Mirror(existing?.Mirror ?? false);
        if (sheet.ShowDialog() != true) return;
        if (await Edit("Updating placement…", () => engine.Place(cell, existing?.Target ?? target!(),
            [x()!.Value, y()!.Value], angle(), mirror(), element))) Canvas.Fit();
    }

    private async void RemoveClicked(object sender, RoutedEventArgs e)
    {
        if (instanceKey is not { } key || placement is not { Array: false } info || !Canvas.HasCurrentFrame) return;
        if (MessageBox.Show(this, $"Remove placement #{key.Element} of {info.Target} from {key.Cell}?\n\n" +
            "All instances of the parent will reflect this change. The target definition stays in the document.",
            "Remove instance", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) != MessageBoxResult.Yes) return;
        await Edit("Removing placement…", () => engine.RemoveInstance(key.Cell, key.Element));
    }
}
