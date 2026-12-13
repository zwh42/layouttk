using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;

namespace Layouttk;

public partial class MainWindow
{
    private void UpdateChrome(bool dark)
    {
        void Tone(string key, string light, string night, Brush contrast)
        {
            Resources[key] = SystemParameters.HighContrast ? contrast :
                new SolidColorBrush((Color)ColorConverter.ConvertFromString(dark ? night : light));
        }
        Tone("PanelTone", "#FAF9FC", "#1D1A26", SystemColors.WindowBrush);
        Tone("Hairline", "#ECEAF2", "#302B3C", SystemColors.WindowTextBrush);
        Tone("ToolInk", "#211D2B", "#F6F4FC", SystemColors.WindowTextBrush);
        Tone("SubtleInk", "#655F73", "#C2BDCF", SystemColors.WindowTextBrush);
        Tone("AccentTone", "#6D3DE1", "#B498FF", SystemColors.HighlightBrush);
        Tone("AccentSoft", "#EEE9FF", "#34294C", SystemColors.WindowBrush);
        Tone("AccentInk", "#FFFFFF", "#17141F", SystemColors.HighlightTextBrush);
    }

    private void RefreshLayers(Document doc, uint[]? reveal = null)
    {
        static string Count(int n, string unit) => $"{n:N0} {unit}{(n == 1 ? "" : "s")}";
        FileInfo.Text = $"{DisplayName}\n{doc.DbuNm:G8} nm/DBU\n" +
            $"{Count(doc.Cells.Length, "cell")}    {Count(doc.Layers.Length, "layer")}";
        Canvas.SetDocument(doc);
        var hidden = layers.Where(row => !row.Shown).Select(row => (row.Pair[0], row.Pair[1])).ToHashSet();
        layers = doc.Layers.Select((layer, i) => new LayerRow(layer, Canvas.Swatch(i)) {
            Shown = !hidden.Contains((layer.Number, layer.Datatype)) ||
                reveal is [var n, var d] && n == layer.Number && d == layer.Datatype
        }).ToArray();
        ShowLayerResults();
    }

    private void ChooseLayer(object sender, RoutedEventArgs e)
    {
        if (sender is Button { DataContext: LayerRow row }) SetLayer(row.Pair);
    }

    private void SetLayer(uint[] pair)
    {
        LayerNumber.Text = pair[0].ToString();
        Datatype.Text = pair[1].ToString();
    }

    private void RefreshSettings()
    {
        bool layer = uint.TryParse(LayerNumber.Text, out _);
        bool datatype = uint.TryParse(Datatype.Text, out _);
        bool grid = long.TryParse(GridStep.Text, out long step) && step > 0;
        bool width = long.TryParse(PathWidth.Text, out long size) && size > 0;
        void Mark(TextBox field, bool valid)
        {
            if (valid) field.ClearValue(BorderBrushProperty);
            else field.BorderBrush = Brushes.IndianRed;
        }
        Mark(LayerNumber, layer);
        Mark(Datatype, datatype);
        Mark(GridStep, grid);
        Mark(PathWidth, width);
        Canvas.GridValid = grid;
        if (grid) Canvas.SetGrid(step, width ? size : 1);
        ApplyBoolean.IsEnabled = RelayerButton.IsEnabled = layer && datatype;
        RelayerButton.Content = layer && datatype ? $"Move to {LayerNumber.Text.Trim()}/{Datatype.Text.Trim()}" : "Set output layer";
        ApplyBoolean.Content = layer && datatype ? $"Apply to {LayerNumber.Text.Trim()}/{Datatype.Text.Trim()}" : "Set output layer";
    }

    private uint[]? OutputLayer()
    {
        if (uint.TryParse(LayerNumber.Text, out uint layer) && uint.TryParse(Datatype.Text, out uint datatype))
            return [layer, datatype];
        Status.Text = "Enter a nonnegative layer and datatype (32-bit integers).";
        return null;
    }

    private void ChooseTool(object sender, RoutedEventArgs e) =>
        SetTool(Enum.Parse<Mode>((string)((RadioButton)sender).Content));

    private void SetTool(Mode mode)
    {
        Modes.Children.OfType<RadioButton>().First(button => (string)button.Content == mode.ToString()).IsChecked = true;
        Canvas.Choose(mode);
        Canvas.Focus();
        Status.Text = mode switch {
            Mode.Marquee => "Drag around local shapes. Hold Shift to extend the selection.",
            Mode.Rectangle => "Drag between opposite corners. Escape cancels.",
            Mode.Polygon or Mode.Path => "Click vertices. Double-click or press Enter to finish. Escape cancels.",
            Mode.Pan => "Drag to pan. Use the wheel to zoom.",
            Mode.Measure => "Click two points to measure. Escape clears the ruler.",
            _ => "Click to select. Shift+click toggles additional shapes. Drag to move."
        };
    }

    private (uint[] Layer, long Width)? DrawingParameters()
    {
        if (active == null || OutputLayer() is not uint[] layer) return null;
        long.TryParse(PathWidth.Text, out long width);
        if (!long.TryParse(GridStep.Text, out long step) || step <= 0 || Canvas.Tool == Mode.Path && width <= 0)
        {
            Status.Text = "Grid and path width must be positive integer DBU.";
            return null;
        }
        return (layer, width);
    }

    private async Task Draw(string kind, long[][] points)
    {
        if (active == null || DrawingParameters() is not (var layer, var width)) return;
        string cell = active.Name;
        await Edit("Adding geometry…", () => engine.Draw(cell, layer, kind, points, width), layer);
        Canvas.Focus();
    }

    private void InspectGeometry(Item? item)
    {
        var items = Canvas.Selection;
        bool editable = item?.Editable == true;
        ShapeActions.IsEnabled = editable;
        ShapeActions.Visibility = editable && !Canvas.HasHandles ? Visibility.Visible : Visibility.Collapsed;
        HandlesButton.Visibility = VertexButton.Visibility = item?.Editable == true && items.Length == 1
            ? Visibility.Visible : Visibility.Collapsed;
        bool eligible = items is [{ BooleanEligible: true }, { BooleanEligible: true }];
        BooleanActions.IsEnabled = eligible;
        BooleanActions.Visibility = eligible ? Visibility.Visible : Visibility.Collapsed;
        BooleanHint.Text = "Keep originals retains A and B even if the result is empty.";
    }

    private int[]? EditableSelection()
    {
        var items = Canvas.Selection;
        if (items.Length == 0 || items.Any(i => !i.Editable || i.Cell != active?.Name)) return null;
        if (!Canvas.HasCurrentFrame)
        {
            Status.Text = "Wait for the current view to finish drawing before editing the selection.";
            return null;
        }
        return items.Select(i => i.Element).ToArray();
    }

    private async void VerticesClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || EditableSelection() is not [var element]) return;
        string cell = active.Name;
        // The displayed outline may be decimated or widened. Read the original coordinates.
        StoredGeometry? geometry = null;
        await Run("Reading vertices…", async () => geometry = await engine.Geometry(cell, element));
        if (geometry == null || closing) return;
        var dialog = new VertexDialog(cell, element, geometry) { Owner = this };
        if (dialog.ShowDialog() == true)
            await Edit("Updating vertices…", () => engine.Reshape(cell, element, dialog.Points, dialog.LineWidth));
    }

    private async Task TranslateSelection(World offset)
    {
        if (active == null || EditableSelection() is not int[] elements) return;
        string cell = active.Name;
        await Edit("Translating…", () => engine.Translate(cell, elements, (long)offset.X, (long)offset.Y));
        Canvas.Focus();
    }

    private async void TranslateClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || document == null || EditableSelection() is not int[] elements) return;
        string cell = active.Name;
        var dialog = new EditDialog(cell, elements[0], document.DbuNm, elements: elements) { Owner = this };
        if (dialog.ShowDialog() == true)
            await Edit("Translating…", () => engine.Translate(cell, elements, dialog.OffsetX, dialog.OffsetY));
    }

    private async void DeleteClicked(object sender, RoutedEventArgs e)
    {
        if (Canvas.HasHandles) { Canvas.DeleteHandle(); return; }
        if (active == null || EditableSelection() is not int[] elements) return;
        string cell = active.Name;
        await Edit("Deleting…", () => engine.Delete(cell, elements));
    }

    private async void BooleanClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || !BooleanActions.IsEnabled || EditableSelection() is not [var a, var b]
            || OutputLayer() is not uint[] layer) return;
        string cell = active.Name;
        string operation = (string)((ComboBoxItem)Operation.SelectedItem).Tag;
        bool keep = KeepOriginals.IsChecked == true;
        await Edit("Combining geometry…", () => engine.Boolean(cell, [a, b], operation, layer, keep), layer);
    }
}
