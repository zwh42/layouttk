using System.ComponentModel;
using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Shapes;

using static Layouttk.Ui;

namespace Layouttk;

public partial class PolygonEditor : Window
{
    // Keep the text until Apply so an incomplete "-" or an overflow cannot
    // silently turn into zero or round through double at the i64 limits.
    private sealed class Row(string x, string y, Action changed)
    {
        public int Id { get; set; }
        public string X { get; set { field = value; changed(); } } = x;
        public string Y { get; set { field = value; changed(); } } = y;
    }

    private readonly PolygonInfo source;
    private readonly Func<long[][], bool, Task> save;
    private readonly bool canIsolate;
    private readonly List<Row> rows;
    private Point[] projected = [];
    private bool saving;
    private readonly uint? dbuPm;
    private bool inMicrons;

    internal PolygonEditor(PolygonInfo source, double nm, uint? pm, Func<long[][], bool, Task> save,
        bool canIsolate = false)
    {
        this.source = source;
        this.save = save;
        this.canIsolate = canIsolate;
        dbuPm = pm;
        InitializeComponent();
        Heading.Text = $"{source.Cell}  ·  #{source.Element}  ·  {source.Layer[0]}/{source.Layer[1]}";
        Heading.ToolTip = Heading.Text;
        Microns.Visibility = pm is > 0 ? Visibility.Visible : Visibility.Collapsed;
        Units.Text = F($"Cell-local coordinates · {nm:G8} nm/DBU · Properties {source.Properties}\n") +
            T("Double-click X or Y to edit. Leave off the closing point.");
        Confirm.Visibility = source.Shared && !canIsolate ? Visibility.Visible : Visibility.Collapsed;
        Scope.Visibility = canIsolate ? Visibility.Visible : Visibility.Collapsed;
        rows = source.Points.Select(p => MakeRow(p[0], p[1])).ToList();
        Rebind(0);
    }

    private void Rebind(int index)
    {
        for (int i = 0; i < rows.Count; ++i) rows[i].Id = i + 1;
        // WPF's star columns can start at the 20 DIP default until a later
        // layout pass. Reserve enough room for both signs and every digit.
        Table.Columns[1].MinWidth = Math.Max(116, 26 + 8 * rows.Max(row => row.X.Length));
        Table.Columns[2].MinWidth = Math.Max(116, 26 + 8 * rows.Max(row => row.Y.Length));
        Table.ItemsSource = null;
        Table.ItemsSource = rows;
        SelectIndex(index);
        RefreshPreview();
    }

    private void SelectIndex(int index)
    {
        if (index < 0 || index >= rows.Count) return;
        Table.SelectedIndex = index;
        Table.ScrollIntoView(rows[index]);
    }

    private Row MakeRow(long x, long y) => new(Format(x), Format(y), RefreshPreview);

    private string Format(long value)
    {
        if (!inMicrons || dbuPm is not uint pm) return value.ToString(CultureInfo.InvariantCulture);
        Int128 picometres = (Int128)value * pm;
        var mag = Int128.Abs(picometres);
        string digits = (mag % 1_000_000).ToString("D6", CultureInfo.InvariantCulture).TrimEnd('0');
        return (value < 0 ? "-" : "") + (mag / 1_000_000).ToString(CultureInfo.InvariantCulture)
            + (digits.Length > 0 ? "." + digits : "");
    }

    private bool Parse(string value, out long result)
    {
        result = 0;
        string text = value.Trim();
        if (text.Length is 0 or > 36) return false;
        bool negative = text[0] == '-';
        if (negative || text[0] == '+') text = text[1..];
        var parts = text.Split('.');
        if (parts.Length > (inMicrons ? 2 : 1)) return false;
        string fraction = parts.Length == 2 ? parts[1] : "";
        string digits = parts[0] + fraction;
        if (fraction.Length > 6 || digits.Length == 0 || !digits.All(char.IsAsciiDigit)) return false;
        if (inMicrons) digits += new string('0', 6 - fraction.Length);
        if (!Int128.TryParse(digits, NumberStyles.None, CultureInfo.InvariantCulture, out Int128 n)) return false;
        if (inMicrons)
        {
            if (dbuPm is not uint pm || pm == 0 || n % pm != 0) return false;
            n /= pm;
        }
        if (negative) n = -n;
        if (n < long.MinValue || n > long.MaxValue) return false;
        result = (long)n;
        return true;
    }

    private void SwitchUnit(object sender, RoutedEventArgs e)
    {
        if (rows == null || Microns.IsChecked == inMicrons) return;
        Table.CommitEdit();
        var points = ReadPoints();
        if (points == null || dbuPm is not > 0)
        {
            Microns.IsChecked = inMicrons;
            return;
        }
        inMicrons = !inMicrons;
        string unit = inMicrons ? "µm" : "DBU";
        Table.Columns[1].Header = $"X ({unit})";
        Table.Columns[2].Header = $"Y ({unit})";
        int selected = Table.SelectedIndex;
        rows.Clear();
        rows.AddRange(points.Select(p => MakeRow(p[0], p[1])));
        Rebind(selected);
    }

    private long[][]? ReadPoints()
    {
        var result = new long[rows.Count][];
        for (int i = 0; i < rows.Count; ++i)
        {
            if (!Parse(rows[i].X, out long x) || !Parse(rows[i].Y, out long y))
            {
                Error.Text = inMicrons ? F($"Vertex {i + 1} needs µm on the DBU grid (up to six decimals).")
                    : F($"Vertex {i + 1} needs two signed 64-bit integers.");
                return null;
            }
            result[i] = [x, y];
        }
        Error.Text = "";
        return result;
    }

    private void InsertRow(object sender, RoutedEventArgs e)
    {
        var p = ReadPoints();
        int i = Table.SelectedIndex;
        if (p == null || i < 0 || p.Length >= 8190) return;
        static long Mid(long a, long b) => (long)(((decimal)a + b) / 2);
        var b = p[(i + 1) % p.Length];
        rows.Insert(i + 1, MakeRow(Mid(p[i][0], b[0]), Mid(p[i][1], b[1])));
        Rebind(i + 1);
    }

    private void RemoveRow(object sender, RoutedEventArgs e)
    {
        int i = Table.SelectedIndex;
        if (rows.Count <= 3 || i < 0) return;
        rows.RemoveAt(i);
        Rebind(Math.Min(i, rows.Count - 1));
    }

    private void ConfirmChange(object sender, RoutedEventArgs e) => RefreshPreview();
    private void SelectRow(object sender, SelectionChangedEventArgs e) => RefreshPreview();
    private void PreviewSize(object sender, SizeChangedEventArgs e) => RefreshPreview();

    private void RefreshPreview()
    {
        if (rows == null) return;
        Preview.Children.Clear();
        projected = [];
        var points = ReadPoints();
        int at = Table.SelectedIndex;
        Count.Text = F($"{rows.Count} points");
        Insert.IsEnabled = points != null && rows.Count < 8190 && at >= 0;
        Remove.IsEnabled = rows.Count > 3 && at >= 0;
        Apply.IsEnabled = points != null && rows.Count is >= 3 and <= 8190 &&
            (!source.Shared || canIsolate || Confirm.IsChecked == true) && (points.Length != source.Points.Length ||
                points.Where((p, i) => !p.SequenceEqual(source.Points[i])).Any());
        if (points == null || points.Length == 0 || Preview.ActualWidth <= 56 || Preview.ActualHeight <= 56) return;
        decimal x0 = points.Min(p => p[0]), x1 = points.Max(p => p[0]);
        decimal y0 = points.Min(p => p[1]), y1 = points.Max(p => p[1]);
        double scale = Math.Min((Preview.ActualWidth - 56) / Math.Max(1, (double)(x1 - x0)),
                                (Preview.ActualHeight - 56) / Math.Max(1, (double)(y1 - y0)));
        projected = points.Select(p => new Point(
            Preview.ActualWidth / 2 + scale * (double)(p[0] - (x0 + x1) / 2),
            Preview.ActualHeight / 2 - scale * (double)(p[1] - (y0 + y1) / 2))).ToArray();
        Preview.Children.Add(new Polygon { Points = new PointCollection(projected), Stroke = Brushes.SkyBlue,
            StrokeThickness = 1.7, Fill = new SolidColorBrush(Color.FromArgb(68, 85, 217, 246)) });
        for (int i = 0; i < projected.Length; ++i)
        {
            if (projected.Length > 48 && i != at) continue;
            var p = projected[i];
            var color = at == i ? Brushes.Gold : Brushes.White;
            var dot = new Ellipse { Width = 8, Height = 8, Fill = color };
            Canvas.SetLeft(dot, p.X - 4);
            Canvas.SetTop(dot, p.Y - 4);
            Preview.Children.Add(dot);
            var label = new TextBlock { Text = (i + 1).ToString(), Foreground = color };
            Canvas.SetLeft(label, Math.Min(Preview.ActualWidth - 34, p.X + 5));
            Canvas.SetTop(label, p.Y - 20);
            Preview.Children.Add(label);
        }
    }

    private void SelectPoint(object sender, MouseButtonEventArgs e)
    {
        var p = e.GetPosition(Preview);
        if (projected.Length > 0)
            SelectIndex(Enumerable.Range(0, projected.Length).MinBy(i => (projected[i] - p).LengthSquared));
    }

    protected override void OnClosing(CancelEventArgs e)
    {
        if (saving) e.Cancel = true;
        base.OnClosing(e);
    }

    private async void Commit(object sender, RoutedEventArgs e)
    {
        Table.CommitEdit();
        var points = ReadPoints();
        if (!Apply.IsEnabled || points == null || saving) return;
        IsEnabled = false;
        saving = true;
        try
        {
            await save(points, canIsolate && OnlyHere.IsChecked == true);
            saving = false;
            DialogResult = true;
        }
        catch (Exception error)
        {
            Error.Text = error.Message;
            saving = false;
            IsEnabled = true;
        }
    }

    internal void CheckCoordinateColumns()
    {
        for (int i = 1; i <= 2; ++i)
        {
            var column = Table.Columns[i];
            string expected = i == 1 ? "X (DBU)" : "Y (DBU)";
            if (!Equals(column.Header, expected) || column.ActualWidth < 116)
                throw new InvalidDataException($"Vertex column {i} width {column.ActualWidth} or header {column.Header} is incorrect.");
        }
    }

    internal long[][] SmokeChange(long x)
    {
        if (dbuPm is > 0)
        {
            Microns.IsChecked = true;
            if (!inMicrons) throw new InvalidDataException("Cannot switch to micrometres.");
            foreach (long p in new long[] { long.MinValue, -1234, -1, 0, 1, long.MaxValue })
                if (!Parse(Format(p), out long recovered) || p != recovered)
                    throw new InvalidDataException("Decimal coordinate round trip failed.");
            rows[0].X = ".0000001";
            if (Apply.IsEnabled) throw new InvalidDataException("Off-grid value accepted.");
            Microns.IsChecked = false;
            if (!inMicrons) throw new InvalidDataException("Off-grid value discarded.");
        }
        rows[0].X = Format(x);
        if (!Apply.IsEnabled) throw new InvalidDataException("Vertex editor cannot apply change.");
        return ReadPoints() ?? throw new InvalidDataException("Invalid vertices.");
    }

    internal long[][] SmokeIsolate()
    {
        if (!canIsolate || OnlyHere.IsChecked != true || Scope.Visibility != Visibility.Visible)
            throw new InvalidDataException("A placed polygon must default to Only here.");
        rows[2].Y = "3600";
        if (!Apply.IsEnabled) throw new InvalidDataException("Single placement edit unavailable.");
        return ReadPoints() ?? throw new InvalidDataException("Invalid vertices.");
    }
}
