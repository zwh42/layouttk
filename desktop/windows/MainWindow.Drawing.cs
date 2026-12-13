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
        Layers.ItemsSource = layers;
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
        ApplyBoolean.IsEnabled = layer && datatype;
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
        SetTool((Mode)Modes.Children.IndexOf((RadioButton)sender));

    private void SetTool(Mode mode)
    {
        ((RadioButton)Modes.Children[(int)mode]).IsChecked = true;
        Canvas.Choose(mode);
        Canvas.Focus();
        Status.Text = mode switch {
            Mode.Rectangle => "Drag between opposite corners. Escape cancels.",
            Mode.Polygon or Mode.Path => "Click vertices. Double-click or press Enter to finish. Escape cancels.",
            Mode.Pan => "Drag to pan. Use the wheel to zoom.",
            Mode.Measure => "Click two points to measure. Escape clears the ruler.",
            _ => "Click A, Shift+click B. Drag a selected shape to move it."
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
        ShapeActions.Visibility = item?.Editable == true ? Visibility.Visible : Visibility.Collapsed;
        VertexButton.Visibility = item?.Editable == true && Canvas.Secondary == null
            ? Visibility.Visible : Visibility.Collapsed;
        BooleanActions.IsEnabled = item?.BooleanEligible == true && Canvas.Secondary?.BooleanEligible == true;
        BooleanHint.Text = BooleanActions.IsEnabled
            ? "Choose Keep originals to retain A and B, even if the result is empty."
            : "Select two local rectangles or polygons. Click A, then Shift+click B.";
    }

    private int[]? EditableSelection()
    {
        if (selected is not { Editable: true } a || a.Cell != active?.Name) return null;
        return Canvas.Secondary switch {
            null => [a.Element],
            { Editable: true } b when b.Cell == a.Cell && a.Element != b.Element => [a.Element, b.Element],
            _ => null
        };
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
