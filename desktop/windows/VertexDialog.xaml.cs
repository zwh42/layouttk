using System.Globalization;
using System.Windows;

namespace Layouttk;

internal partial class VertexDialog : Window
{
    internal long[][] Points { get; private set; } = [];
    internal long? LineWidth { get; private set; }
    private readonly bool path;

    internal VertexDialog(string cell, int element, StoredGeometry geometry)
    {
        InitializeComponent();
        path = geometry.Kind == "path";
        TargetName.ToolTip = TargetName.Text = $"{cell} · {geometry.Kind} #{element} · {geometry.Layer[0]}/{geometry.Layer[1]}";
        Instructions.Text = "Enter one X,Y pair per line in integer DBU. " +
            (path ? "Edit the path centerline." : "Omit the closing vertex.") +
            " This change affects every instance of this cell.";
        WidthRow.Visibility = path ? Visibility.Visible : Visibility.Collapsed;
        PathWidth.Text = geometry.Width?.ToString(CultureInfo.InvariantCulture) ?? "";
        Coordinates.Text = string.Join(Environment.NewLine, geometry.Points.Select(p =>
            FormattableString.Invariant($"{p[0]}, {p[1]}")));
        Hint.Text = $"{geometry.Points.Length:N0} vertices";
        Loaded += (_, _) => Coordinates.Focus();
    }

    private static bool Integer(string text, out long n) =>
        long.TryParse(text, NumberStyles.Integer, CultureInfo.InvariantCulture, out n);

    private void Accept(object sender, RoutedEventArgs e)
    {
        if (path)
        {
            if (!Integer(PathWidth.Text, out long width) || width <= 0)
            {
                Hint.Text = "Enter a positive integer width in DBU.";
                PathWidth.Focus();
                return;
            }
            LineWidth = width;
        }
        List<long[]> points = [];
        using var reader = new System.IO.StringReader(Coordinates.Text);
        int line = 0;
        while (reader.ReadLine() is string value)
        {
            line++;
            if (string.IsNullOrWhiteSpace(value)) continue;
            if (value.Split(',') is not [var a, var b] || !Integer(a, out long x) || !Integer(b, out long y))
            {
                Hint.Text = $"Line {line} needs two signed integers separated by a comma.";
                Coordinates.Focus();
                return;
            }
            points.Add([x, y]);
        }
        if (!path && points.Count > 1 && points[0].SequenceEqual(points[^1])) points.RemoveAt(points.Count - 1);
        if (points.Count < (path ? 2 : 3))
        {
            Hint.Text = path ? "A path needs at least two vertices." : "A polygon needs at least three vertices.";
            return;
        }
        Points = points.ToArray();
        DialogResult = true;
    }
}
