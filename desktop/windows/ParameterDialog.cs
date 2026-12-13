using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;

namespace Layouttk;

// A single native parameter sheet per command. Values never enter the worker until all fields validate.
internal sealed class ParameterDialog : Window
{
    private readonly StackPanel fields = new();
    private readonly TextBlock error = new() { TextWrapping = TextWrapping.Wrap, Margin = new(0, 10, 0, 0) };
    private readonly List<Func<string?>> checks = [];
    private readonly List<TextBox> inputs = [];
    private readonly Button apply = new() { MinWidth = 96, Margin = new(8, 0, 0, 0), IsDefault = true };

    internal ParameterDialog(Window owner, string title, string cell, string hint, string action)
    {
        Owner = owner;
        Title = title;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Width = 450;
        MaxHeight = Math.Max(320, SystemParameters.WorkArea.Height - 48);
        SizeToContent = SizeToContent.Height;
        ResizeMode = ResizeMode.NoResize;
        ShowInTaskbar = false;
        var panel = new DockPanel { Margin = new Thickness(22, 18, 22, 20) };
        var footer = new StackPanel();
        DockPanel.SetDock(footer, Dock.Bottom);
        AutomationProperties.SetLiveSetting(error, AutomationLiveSetting.Polite);
        footer.Children.Add(error);
        var buttons = new StackPanel { Orientation = Orientation.Horizontal,
            HorizontalAlignment = HorizontalAlignment.Right, Margin = new(0, 16, 0, 0) };
        buttons.Children.Add(new Button { Content = "Cancel", IsCancel = true, MinWidth = 84 });
        apply.Content = action;
        apply.Click += (_, _) => { if (Validate()) DialogResult = true; };
        buttons.Children.Add(apply);
        footer.Children.Add(buttons);
        panel.Children.Add(footer);
        fields.Children.Add(new TextBlock { Text = cell, ToolTip = cell, TextTrimming = TextTrimming.CharacterEllipsis,
            FontSize = 17, FontWeight = FontWeights.SemiBold });
        fields.Children.Add(new TextBlock { Text = hint, TextWrapping = TextWrapping.Wrap, Margin = new(0, 7, 0, 12) });
        panel.Children.Add(new ScrollViewer { Content = fields, VerticalScrollBarVisibility = ScrollBarVisibility.Auto });
        Content = panel;
        Loaded += (_, _) =>
        {
            Validate();
            if (inputs.FirstOrDefault() is TextBox first) { first.Focus(); first.SelectAll(); }
        };
    }

    internal void Check(Func<string?> test) => checks.Add(test);

    private bool Validate()
    {
        string? issue = checks.Select(test => test()).FirstOrDefault(message => message != null);
        error.Text = issue ?? "";
        return apply.IsEnabled = issue == null;
    }

    private void Add(string label, Control input)
    {
        var row = new DockPanel { Margin = new Thickness(0, 4, 0, 4) };
        row.Children.Add(new TextBlock { Text = label, Width = 146, VerticalAlignment = VerticalAlignment.Center });
        AutomationProperties.SetName(input, label);
        row.Children.Add(input);
        fields.Children.Add(row);
    }

    internal Func<long?> Number(string label, long? value, long min = long.MinValue, long max = long.MaxValue)
    {
        var field = new TextBox { Text = value?.ToString(CultureInfo.InvariantCulture) ?? "",
            TextAlignment = TextAlignment.Right, FontFamily = new FontFamily("Consolas") };
        Add(label, field);
        inputs.Add(field);
        long? Read() => long.TryParse(field.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var n)
            && n >= min && n <= max ? n : null;
        Check(() => Read() != null || value == null && string.IsNullOrWhiteSpace(field.Text)
            ? null : $"{label} needs an integer between {min} and {max}.");
        field.TextChanged += (_, _) => Validate();
        return Read;
    }

    internal Func<string> CellName(string initial)
    {
        var field = new TextBox { Text = initial, FontFamily = new FontFamily("Consolas") };
        Add("Cell name", field);
        inputs.Add(field);
        Check(() => field.Text.Length == 0 || field.Text.Any(c => c < '!' || c > '~')
            ? "Use printable ASCII characters without spaces." : null);
        field.TextChanged += (_, _) => Validate();
        return () => field.Text;
    }

    internal Func<double> Angle(double initial)
    {
        var input = new TextBox { Text = initial.ToString("R", CultureInfo.InvariantCulture),
            TextAlignment = TextAlignment.Right, FontFamily = new FontFamily("Consolas") };
        Add("Angle (° CCW)", input);
        inputs.Add(input);
        Check(() => double.TryParse(input.Text, NumberStyles.Float, CultureInfo.InvariantCulture, out double n) &&
            double.IsFinite(n) ? null : "Enter a finite angle using a decimal point.");
        input.TextChanged += (_, _) => Validate();
        return () => double.Parse(input.Text, NumberStyles.Float, CultureInfo.InvariantCulture);
    }

    internal Func<bool> Mirror(bool initial)
    {
        var input = new CheckBox { Content = "Mirror across X before rotation", IsChecked = initial, Margin = new(0, 8, 0, 0) };
        fields.Children.Add(input);
        return () => input.IsChecked == true;
    }

    internal Func<T> Choice<T>(string label, T[] choices, int selected = 0) where T : notnull
    {
        var input = new ComboBox { ItemsSource = choices, SelectedIndex = selected, IsTextSearchEnabled = true };
        Add(label, input);
        Check(() => input.SelectedIndex < 0 ? $"Select {label}." : null);
        input.SelectionChanged += (_, _) => Validate();
        return () => choices[input.SelectedIndex];
    }

    internal Func<uint[]> Output(uint[] pair)
    {
        var number = Number("Output layer", pair[0], 0, uint.MaxValue);
        var datatype = Number("Output datatype", pair[1], 0, uint.MaxValue);
        return () => [(uint)number()!.Value, (uint)datatype()!.Value];
    }
}
