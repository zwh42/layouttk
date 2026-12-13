using System.Windows;
using System.Windows.Controls;

namespace Layouttk;

public partial class MainWindow
{
    private sealed record Option(string Title, string Operation)
    {
        public override string ToString() => Title;
    }

    private async void TransformClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || EditableSelection() is not int[] elements) return;
        string cell = active.Name;
        var sheet = new ParameterDialog(this, "Transform selection", $"{cell} · {elements.Length:N0} selected",
            "Leave both coordinates blank to use the shared center of polygon vertices and path joints. " +
            "The engine aligns rotations to the DBU grid. Enter both coordinates to set a fixed pivot.", "Transform");
        var operation = sheet.Choice<Option>("Transform", [
            new("90° counterclockwise", "rotate_ccw"), new("90° clockwise", "rotate_cw"),
            new("Flip left / right", "flip_x"), new("Flip top / bottom", "flip_y")
        ]);
        var x = sheet.Number("Pivot X (DBU)", null);
        var y = sheet.Number("Pivot Y (DBU)", null);
        sheet.Check(() => x().HasValue == y().HasValue ? null : "Enter both coordinates or clear both.");
        if (sheet.ShowDialog() != true) return;
        long[]? pivot = x() is long px && y() is long py ? [px, py] : null;
        await Edit("Transforming…", () => engine.Transform(cell, elements, operation().Operation, pivot));
    }

    private async void DuplicateClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || EditableSelection() is not int[] elements) return;
        string cell = active.Name;
        var sheet = new ParameterDialog(this, "Duplicate selection", $"{cell} · {elements.Length:N0} selected",
            "Columns and rows include the original. Each copy is independent. Negative pitches place copies " +
            "to the left or below. At most 4,096 positions and 4,096 new records.", "Duplicate");
        var boxes = Canvas.Selection.Select(i => i.LocalBounds).OfType<long[]>().ToArray();
        long Pitch(int axis) => boxes.Length == 0 ? 1000 :
            (long)Math.Min(long.MaxValue, (decimal)boxes.Max(b => b[axis + 2]) - boxes.Min(b => b[axis]) + Canvas.GridStep);
        var columns = sheet.Number("Columns", 2, 1, 4096);
        var rows = sheet.Number("Rows", 1, 1, 4096);
        var dx = sheet.Number("X pitch (DBU)", Pitch(0));
        var dy = sheet.Number("Y pitch (DBU)", Pitch(1));
        sheet.Check(() => (columns() * rows()) switch {
            1 => "Repeat at least one axis.",
            > 4096 => "Choose up to 4,096 positions.",
            var count when (count - 1) * elements.Length > 4096 => "Choose fewer copies or select fewer shapes.",
            _ when columns() > 1 && dx() == 0 || rows() > 1 && dy() == 0 => "Repeated axes need nonzero pitches.",
            _ => null
        });
        if (sheet.ShowDialog() != true) return;
        await Edit("Duplicating…", () => engine.Duplicate(cell, elements,
            (int)columns()!.Value, (int)rows()!.Value, dx()!.Value, dy()!.Value));
    }

    private async void RelayerClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || EditableSelection() is not int[] elements || OutputLayer() is not uint[] layer) return;
        string cell = active.Name;
        await Edit("Changing layer…", () => engine.Relayer(cell, elements, layer), layer);
    }

    private async void RingClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || OutputLayer() is not uint[] layer) return;
        string cell = active.Name;
        var sheet = new ParameterDialog(this, "Ring resonator", cell,
            "All lengths are integer DBU. The ring and straight bus below share a width. " +
            "Radius is measured to the centerline and gap between edges. Creates filled geometry only.", "Insert");
        var output = sheet.Output(layer);
        var x = sheet.Number("Center X", 0);
        var y = sheet.Number("Center Y", 0);
        var radius = sheet.Number("Radius", 5000, 1);
        var width = sheet.Number("Width", 500, 2);
        var gap = sheet.Number("Gap", 200, 1);
        var length = sheet.Number("Bus length", 16000, 2);
        sheet.Check(() => width() % 2 != 0 || length() % 2 != 0 ? "Width and bus length must be even." :
            radius() <= width() / 2 ? "Radius must exceed half the width." :
            length() < 2m * radius() + width() ? "The bus must span the full outer diameter." : null);
        if (sheet.ShowDialog() != true) return;
        var pair = output();
        if (await Edit("Creating resonator…", () => engine.Ring(cell, pair, [x()!.Value, y()!.Value],
            radius()!.Value, width()!.Value, gap()!.Value, length()!.Value), pair))
        {
            SetLayer(pair);
            Canvas.Fit();
            Canvas.Focus();
        }
    }

    private static uint[] Pair(Layer layer) => [layer.Number, layer.Datatype];

    private async void LayerBooleanClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || document == null) return;
        var layers = document.Layers;
        if (layers.Length < 2)
        {
            Status.Text = "Draw local polygons on two different layers before combining layers.";
            return;
        }
        string cell = active.Name;
        var sheet = new ParameterDialog(this, "Layer Boolean", cell,
            "Combine all direct polygons from two layers, including hidden geometry. " +
            "Append to a third layer. Existing shapes and source properties stay in place. " +
            "Instances and text are excluded.", "Combine");
        var a = sheet.Choice("Layer A", layers);
        var b = sheet.Choice("Layer B", layers, 1);
        var operation = sheet.Choice<Option>("Operation", [
            new("Union", "union"), new("Intersection", "intersection"),
            new("Difference (A − B)", "difference"), new("XOR", "xor")
        ]);
        uint[] layer = OutputLayer() ?? [1, 0];
        if (layer.SequenceEqual(Pair(a())) || layer.SequenceEqual(Pair(b())))
        {
            var taken = layers.Where(l => l.Datatype == 0).Select(l => l.Number).ToHashSet();
            uint n = 1;
            while (taken.Contains(n)) n++;
            layer = [n, 0];
        }
        var output = sheet.Output(layer);
        sheet.Check(() => a() == b() ? "Choose two different source layers." :
            output().SequenceEqual(Pair(a())) || output().SequenceEqual(Pair(b())) ?
                "The output must differ from both sources." : null);
        if (sheet.ShowDialog() != true) return;
        var pair = output();
        if (await Edit("Combining layers…", () =>
            engine.LayerBoolean(cell, Pair(a()), Pair(b()), operation().Operation, pair), pair)) SetLayer(pair);
    }

    private void ShowChecks()
    {
        ChecksTab.IsSelected = true;
        CheckScroll.ScrollToTop();
    }

    private async void RulesClicked(object sender, RoutedEventArgs e)
    {
        if (active == null || document == null) return;
        string cell = active.Name;
        var layers = document.Layers;
        if (layers.Length == 0) { Status.Text = "Draw local geometry before inspecting rules."; return; }
        var sheet = new ParameterDialog(this, "Inspect rules", cell,
            "Advisory checks on one local layer, including hidden shapes. Check polygon vertices and path joints " +
            "against the grid, rectangle and path widths, and spacing between axis-aligned rectangles. " +
            "Enter integer DBU or zero to disable a check.", "Inspect");
        var index = OutputLayer() is uint[] layer ? Array.FindIndex(layers, l => Pair(l).SequenceEqual(layer)) : 0;
        var source = sheet.Choice("Layer", layers, Math.Max(0, index));
        var grid = sheet.Number("Grid", Canvas.GridStep, 0);
        var width = sheet.Number("Minimum width", 100, 0);
        var space = sheet.Number("Minimum space", 100, 0);
        sheet.Check(() => grid() == 0 && width() == 0 && space() == 0 ? "Enable at least one check." : null);
        if (sheet.ShowDialog() != true) return;
        await Run("Inspecting local geometry…", async () =>
        {
            var report = await engine.InspectRules(cell, Pair(source()), grid()!.Value, width()!.Value, space()!.Value);
            ShowRules(cell, source(), report);
        });
    }

    private void ShowRules(string cell, Layer layer, RuleReport result)
    {
        ShowChecks();
        ReportTitle.Text = $"Advisory · {layer}";
        bool incomplete = result.Truncated || result.Skipped != 0 || result.Checked == 0;
        Report.Text = $"{cell} · local geometry only\n{result.Checked:N0} checked · {result.Skipped:N0} skipped in part or in full\n" +
            $"{result.Issues.Length:N0} issues · {(result.Truncated ? "truncated" : "untruncated")}" +
            (incomplete ? "\nIncomplete coverage." : "") +
            "\nGrid checks vertices and joints. Width covers rectangles and paths. Spacing covers axis-aligned rectangles only.";
        Locations.Children.Clear();
        foreach (var issue in result.Issues)
        {
            var title = issue.Rule switch {
                "off_grid" => $"Off grid by {issue.Actual} · grid {issue.Required}",
                "space" => $"Spacing {issue.Actual} < {issue.Required}",
                _ => $"Width {issue.Actual} < {issue.Required}"
            };
            var marker = new Button { Content = new TextBlock { Text = $"{title} DBU\n" +
                string.Join(", ", issue.Elements.Select(n => $"#{n}")), TextWrapping = TextWrapping.Wrap },
                Margin = new Thickness(0, 7, 0, 0), HorizontalContentAlignment = HorizontalAlignment.Left,
                ToolTip = "Zoom to affected records" };
            marker.Click += (_, _) =>
            {
                if (active?.Name != cell) return;
                Canvas.Fit(issue.Bounds);
                Canvas.Focus();
            };
            Locations.Children.Add(marker);
        }
    }
}
