using System.ComponentModel;
using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

namespace Layouttk;

public partial class MainWindow
{
    private Item? polygon;
    private long editRevision;
    private bool modified;
    private double dbuNm;
    private uint? dbuPm;
    private string documentPath = "";

    private bool ConfirmDiscard() =>
        (!modified && Canvas.DraftCount == 0) ||
        MessageBox.Show(this, "Discard unsaved polygons? Save a layout copy first to keep edits.",
            "Unsaved edits", MessageBoxButton.YesNo, MessageBoxImage.Warning,
            MessageBoxResult.No) == MessageBoxResult.Yes;

    protected override void OnClosing(CancelEventArgs e)
    {
        if (!smoke && (busy || !ConfirmDiscard())) e.Cancel = true;
        base.OnClosing(e);
    }

    private void SetHistory(bool changed, bool undo, bool redo)
    {
        modified = changed;
        Title = $"{(changed ? "* " : "")}{Path.GetFileName(documentPath)} — layouttk";
        HistoryPanel.Visibility = undo || redo ? Visibility.Visible : Visibility.Collapsed;
        UndoButton.IsEnabled = undo;
        RedoButton.IsEnabled = redo;
        CopyPanel.Header = changed ? "Save edited copy… (Ctrl+S)" : "Save layout copy…";
    }

    private void UpdateDraft()
    {
        var n = Canvas.DraftCount;
        DraftTitle.Text = $"Polygon · {n} vertices";
        BackButton.IsEnabled = n != 0;
        FinishButton.IsEnabled = n >= 3;
        DrawPanel.Visibility = PolygonButton.IsChecked == true ? Visibility.Visible : Visibility.Collapsed;
    }

    private bool LeaveDraft(bool cancel = false)
    {
        if (!cancel && Canvas.DraftCount > 0 &&
            MessageBox.Show(this, "Discard the unfinished polygon?", "Drawing",
                MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes)
            return false;
        PolygonButton.IsChecked = false;
        Canvas.DrawPolygon(false);
        return true;
    }

    private void TogglePolygon(object sender, RoutedEventArgs e)
    {
        if (PolygonButton.IsChecked == true)
        {
            var layer = (Layers.SelectedItem as LayerRow)?.Pair ?? polygon?.Layer ??
                layers.FirstOrDefault(l => l.Shown)?.Pair ?? [1u, 0u];
            DrawLayer.Text = $"{layer[0]}/{layer[1]}";
            MeasureButton.IsChecked = SvgButton.IsChecked = false;
            Canvas.MeasureTool(false);
            Canvas.DrawPolygon(true);
            CopyPanel.IsExpanded = false;
        }
        else if (!LeaveDraft()) PolygonButton.IsChecked = true;
        Canvas.Focus();
    }

    private void BackVertex(object sender, RoutedEventArgs e) { Canvas.Back(); Canvas.Focus(); }
    private void FinishPolygon(object sender, RoutedEventArgs e) => Canvas.FinishPolygon();

    private bool PolygonKey(object sender, KeyEventArgs e)
    {
        switch (Keyboard.Modifiers, e.Key)
        {
            case (ModifierKeys.None, Key.P):
                PolygonButton.IsChecked = PolygonButton.IsChecked != true;
                TogglePolygon(sender, e);
                break;
            case (ModifierKeys.None, Key.Escape) when PolygonButton.IsChecked == true:
                LeaveDraft(true); Canvas.Focus(); break;
            case (ModifierKeys.None, Key.Q) when polygon != null: EditVertices(sender, e); break;
            case (ModifierKeys.None, Key.Delete or Key.Back) when PolygonButton.IsChecked == true:
            case (ModifierKeys.Control, Key.Z) when PolygonButton.IsChecked == true:
                BackVertex(sender, e); break;
            case (ModifierKeys.None, Key.Delete or Key.Back) when polygon != null && Canvas.IsFocused:
                DeletePolygon(sender, e); break;
            case (ModifierKeys.Control, Key.Z): UndoEdit(sender, e); break;
            case (ModifierKeys.Control, Key.Y):
            case (ModifierKeys.Control | ModifierKeys.Shift, Key.Z): RedoEdit(sender, e); break;
            case (ModifierKeys.Control, Key.S): SaveCopy(sender, e); break;
            default: return false;
        }
        return true;
    }

    private void AcceptEdit(EditReport result, uint[]? reveal = null)
    {
        editRevision = result.Revision;
        SetHistory(result.Modified, result.CanUndo, result.CanRedo);
        LeaveDraft(true);
        MeasureButton.IsChecked = SvgButton.IsChecked = false;
        Canvas.MeasureTool(false);
        cells = result.Cells.ToDictionary(c => c.Name);
        if (cells.TryGetValue(active!.Name, out var current)) active = current;
        else
        {
            var top = result.FocusOccurrence is { } path ? path[0][0].GetString() : null;
            active = cells[top ?? result.TopCells[0]];
            lastArea = null;
            Canvas.Reset(active.Bounds);
        }
        if (result.Instance != null)
        {
            ResetTree(result.TopCells);
            SelectNode(active.Name);
        }
        var visibility = layers.ToDictionary(l => (l.Pair[0], l.Pair[1]), l => l.Shown);
        layers = result.Layers.Select((l, i) => new LayerRow(l, LayoutCanvas.Swatch(l, i)) {
            Shown = (reveal != null && reveal[0] == l.Number && reveal[1] == l.Datatype) ||
                visibility.GetValueOrDefault((l.Number, l.Datatype), l.Visible)
        }).ToArray();
        FilterLayers();
        FileInfo.Text = $"{Path.GetFileName(documentPath)}\n{dbuNm:G8} nm/DBU\n" +
            $"{cells.Count:N0} cells    {layers.Length:N0} layers";
        Canvas.SetColors(result.Layers);
        Canvas.ApplyEdit(result, active.Bounds);
        ReportTitle.Text = "Polygon edit";
        Report.Text = $"{result.FocusCell}\n" + (modified ?
            "Unsaved edits. Ctrl+S saves all cells to a new file." : "No unsaved edits.");
        Locations.Children.Clear();
    }

    private async void AddPolygon(long[][] points)
    {
        if (busy || active == null) return;
        if (DrawLayer.Text.Trim().Split('/') is not [var number, var datatype] ||
            !uint.TryParse(number.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out var n) ||
            !uint.TryParse(datatype.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out var d))
        {
            MessageBox.Show(this, "Use two nonnegative integers, for example 7/0.", "Polygon layer");
            DrawLayer.Focus();
            return;
        }
        string cell = active.Name;
        uint[] layer = [n, d];
        bool shared = cells.Values.Any(c => c.Dependencies.Contains(cell));
        if (shared && MessageBox.Show(this, $"Add to every instance of {cell}?", "Shared cell",
            MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) != MessageBoxResult.Yes) return;
        await Run("Adding polygon…", async () => {
            AcceptEdit(await engine.EditPolygon(editRevision, new { action = "add", cell, layer, points }, shared), layer);
        });
        Canvas.Focus();
    }

    private async void EditVertices(object sender, RoutedEventArgs e) => await ChangeSelected(false);
    private async void DeletePolygon(object sender, RoutedEventArgs e) => await ChangeSelected(true);

    private bool? DeleteHereOnly(PolygonInfo info)
    {
        var options = new StackPanel { Margin = new Thickness(20) };
        var dialog = new Window {
            Title = "Delete polygon", Content = options, SizeToContent = SizeToContent.WidthAndHeight,
            ResizeMode = ResizeMode.NoResize, WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = this, ShowInTaskbar = false
        };
        options.Children.Add(new TextBlock {
            Text = $"Delete polygon #{info.Element} in {info.Cell} and its properties?\n" +
                "Only here separates this placement and keeps all others unchanged.",
            MaxWidth = 410, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 14)
        });
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right };
        options.Children.Add(buttons);
        bool? local = null;
        foreach (var (caption, choice) in new (string, bool?)[] {
            ("Cancel", null), ("Delete only here", true), ("Delete everywhere", false)
        })
        {
            var button = new Button { Content = caption, Margin = new Thickness(4, 0, 0, 0),
                Padding = new Thickness(10, 5, 10, 5), IsCancel = choice == null, IsDefault = choice == null };
            button.Click += (_, _) => { local = choice; dialog.Close(); };
            buttons.Children.Add(button);
        }
        dialog.ShowDialog();
        return local;
    }

    private async Task ChangeSelected(bool remove)
    {
        if (polygon is not Item hit) return;
        await Run("Reading original vertices…", async () => {
            var info = await engine.Polygon(hit.Cell, hit.Element);
            if (remove)
            {
                if (hit.Occurrence != null)
                {
                    if (DeleteHereOnly(info) is bool local)
                        AcceptEdit(await engine.EditPolygon(editRevision, info.Delete(), !local,
                            local ? hit.Occurrence : null));
                    return;
                }
                if ((info.Shared || info.Properties > 0) && MessageBox.Show(this,
                    $"Delete polygon #{info.Element} and its properties in all placements of {info.Cell}?",
                    "Shared polygon", MessageBoxButton.YesNo, MessageBoxImage.Warning,
                    MessageBoxResult.No) != MessageBoxResult.Yes) return;
                AcceptEdit(await engine.EditPolygon(editRevision, info.Delete(), info.Shared));
                return;
            }
            var sheet = new PolygonEditor(info, dbuNm, dbuPm, async (points, local) => {
                AcceptEdit(await engine.EditPolygon(editRevision, info.Replace(points), info.Shared && !local,
                    local ? hit.Occurrence : null));
            }, hit.Occurrence != null) { Owner = this };
            sheet.ShowDialog();
        });
        Canvas.Focus();
    }

    private async void UndoEdit(object sender, RoutedEventArgs e) => await History(false);
    private async void RedoEdit(object sender, RoutedEventArgs e) => await History(true);

    private async Task History(bool redo)
    {
        if (!(redo ? RedoButton : UndoButton).IsEnabled || !LeaveDraft()) return;
        await Run(redo ? "Redo…" : "Undo…", async () => {
            AcceptEdit(await engine.History(editRevision, redo));
        });
        Canvas.Focus();
    }

    private async Task SmokePolygons(View view)
    {
        string name = active!.Name;
        var origin = view.At(new Point(view.Width / 2, view.Height / 2));
        long x = (long)origin.X, y = (long)origin.Y;
        long side = Math.Max(30, (long)(view.Scale * 32));
        long[][] points = [[x, y], [x + side, y], [x, y + side]];
        uint[] layer = [202, 3];
        AcceptEdit(await engine.EditPolygon(editRevision, new { action = "add", cell = name, layer, points }), layer);
        Canvas.Present(await Request(view), view);
        if (polygon == null || !modified || !polygon.Layer.SequenceEqual(layer))
            throw new InvalidDataException("New polygon not selected");
        var info = await engine.Polygon(name, polygon.Element);
        var editor = new PolygonEditor(info, dbuNm, dbuPm, (_, _) => Task.CompletedTask);
        var changed = editor.SmokeChange(x + 1);
        editor.Close();
        AcceptEdit(await engine.EditPolygon(editRevision, info.Replace(changed)));
        var after = await engine.Polygon(name, info.Element);
        if (after.Points[0][0] != x + 1) throw new InvalidDataException("Wrong local coordinates");
        AcceptEdit(await engine.EditPolygon(editRevision, after.Delete()));
        AcceptEdit(await engine.History(editRevision, false));
        if ((await engine.Polygon(name, info.Element)).Points[0][0] != x + 1)
            throw new InvalidDataException("Undo did not restore edited polygon");
        AcceptEdit(await engine.History(editRevision, true));
        for (int i = 0; i < 3; ++i) AcceptEdit(await engine.History(editRevision, false));
        if (modified || UndoButton.IsEnabled || !RedoButton.IsEnabled)
            throw new InvalidDataException("History did not restore original document");
    }

    private async Task SmokeOccurrence(View view)
    {
        var hit = (await Request(view)).Items.Single(i => i.Cell == "ebeam_y_1550" && i.Element == 5
            && i.Occurrence is { } path && path[0][2].GetInt32() == 1);
        var info = await engine.Polygon(hit.Cell, hit.Element);
        var editor = new PolygonEditor(info, dbuNm, dbuPm, (_, _) => Task.CompletedTask, true);
        var points = editor.SmokeIsolate();
        editor.Close();
        AcceptEdit(await engine.EditPolygon(editRevision, info.Replace(points), occurrence: hit.Occurrence));
        Canvas.Present(await Request(view), view);
        if (polygon?.Cell != "ebeam_y_1550_U1" || polygon.Points[2][1] != 135600 ||
            !parent.ContainsKey(polygon.Cell)) throw new InvalidDataException("Variant selection or tree failed.");
        AcceptEdit(await engine.History(editRevision, false));
        Canvas.Present(await Request(view), view);
        if (polygon?.Path != hit.Path || parent.ContainsKey("ebeam_y_1550_U1") || modified)
            throw new InvalidDataException("Did not recover the original placement after undo.");
    }
}
