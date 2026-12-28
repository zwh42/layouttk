using System.Globalization;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Controls;

using static Layouttk.Ui;

namespace Layouttk;

internal partial class AreaDialog : Window
{
    private readonly int visible;
    internal long[]? Area { get; private set; }
    internal bool ExportRequested { get; private set; }

    internal AreaDialog(string name, double nm, int visible, long[] current)
    {
        this.visible = visible;
        InitializeComponent();
        CellInfo.Text = $"{name}  ·  1 DBU = {nm:G8} nm";
        Coordinates.Text = string.Join(", ", current.Select(n => n.ToString(CultureInfo.InvariantCulture)));
        Loaded += (_, _) => { Coordinates.Focus(); Coordinates.SelectAll(); };
    }

    internal static long[]? Parse(string value)
    {
        if (Encoding.UTF8.GetByteCount(value) > 512) return null;
        string input = value.Trim().Replace('，', ',');
        if (input.StartsWith("--window=", StringComparison.Ordinal)) input = input[9..];
        var parts = input.Contains(',') ? input.Split(',') :
            input.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length != 4) return null;
        long[] box = new long[4];
        for (int i = 0; i < 4; i++)
            if (!long.TryParse(parts[i].Trim(), NumberStyles.AllowLeadingSign,
                CultureInfo.InvariantCulture, out box[i])) return null;
        return box[0] < box[2] && box[1] < box[3] ? box : null;
    }

    private void Validate(object sender, TextChangedEventArgs args)
    {
        if (!IsInitialized) return;
        Area = Parse(Coordinates.Text);
        Zoom.IsEnabled = Area != null;
        Export.IsEnabled = Area != null && visible > 0;
        Notice.Text = Area == null ? T("Enter four integers with x₀ < x₁ and y₀ < y₁.") :
                      visible == 0 ? T("Show a layer before exporting.") : F($"SVG includes {visible} visible layers.");
    }

    private void Accept(object sender, RoutedEventArgs args)
    {
        if (Area == null) return;
        ExportRequested = sender == Export;
        DialogResult = true;
    }

    internal void Smoke()
    {
        foreach (var invalid in new[] { "0,0,0,1", "1 2 3", "1.5,1,3,4", "1,,2,3,4", "0 1 2 9223372036854775808" })
        {
            Coordinates.Text = invalid;
            if (Area != null || Zoom.IsEnabled || Export.IsEnabled)
                throw new InvalidDataException("Invalid DBU area accepted.");
        }
        Coordinates.Text = "-9223372036854775808，-2，9223372036854775807，+3";
        if (Area is not [long.MinValue, -2, long.MaxValue, 3]) throw new InvalidDataException("DBU range lost.");
        Coordinates.Text = "--window=53000,121000,108000,151000";
        if (Area is not [53000, 121000, 108000, 151000] || !Export.IsEnabled || !Zoom.IsEnabled)
            throw new InvalidDataException("Unable to use an exact SVG window.");
        Coordinates.Text = "53000 121000 108000 151000";
        if (Area is not [53000, 121000, 108000, 151000]) throw new InvalidDataException("SVG coordinates lost.");
    }
}
