using System.Globalization;
using System.Windows;

namespace Layouttk;

internal partial class EditDialog : Window
{
    internal long OffsetX { get; private set; }
    internal long OffsetY { get; private set; }
    internal string LabelText => NewLabel.Text;

    internal EditDialog(string cell, int element, double dbuNm, string? original = null, int[]? elements = null)
    {
        InitializeComponent();
        bool moving = original == null;
        Title = moving ? "Move instance" : "Edit label";
        Apply.Content = moving ? "Move" : "Apply";
        TargetName.ToolTip = TargetName.Text = $"{cell}  ·  {(moving ? "reference" : "label")} {element}";
        Scope.Text = moving
            ? "Move this direct reference within the viewed cell. All placements of that cell will reflect the change."
            : "This edits the definition. The label changes in every instance of this cell.";
        if (elements != null)
        {
            Title = "Translate selection";
            Apply.Content = "Translate";
            string description = elements.Length > 8 ? $"{elements.Length:N0} selected shapes" :
                string.Join(", ", elements.Select(index => $"#{index}"));
            TargetName.ToolTip = TargetName.Text = $"{cell}  ·  {description}";
            Scope.Text = "Translate the selected geometry in this cell. All instances of the cell will reflect the change.";
        }
        Offsets.Visibility = moving ? Visibility.Visible : Visibility.Collapsed;
        NewLabel.Visibility = moving ? Visibility.Collapsed : Visibility.Visible;
        NewLabel.Text = original ?? "";
        Loaded += (_, _) =>
        {
            var input = moving ? Dx : NewLabel;
            input.Focus();
            input.SelectAll();
        };

        void Validate()
        {
            if (moving)
            {
                if (!long.TryParse(Dx.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var x) ||
                    !long.TryParse(Dy.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out var y))
                {
                    Apply.IsEnabled = false;
                    Hint.Text = "Enter two signed 64-bit integers in DBU.";
                    return;
                }
                OffsetX = x;
                OffsetY = y;
                Apply.IsEnabled = x != 0 || y != 0;
                Hint.Text = Apply.IsEnabled
                    ? $"ΔX {x * dbuNm:G9} nm    ΔY {y * dbuNm:G9} nm"
                    : $"1 DBU = {dbuNm:G9} nm. Positive offsets move right and up.";
            }
            else
            {
                bool valid = LabelText.All(c => c is > '\0' and <= '\x7f');
                Apply.IsEnabled = valid && original != LabelText;
                Hint.Text = valid ? "Use ASCII characters." : "Only ASCII without NUL is supported.";
            }
        }
        Dx.TextChanged += (_, _) => Validate();
        Dy.TextChanged += (_, _) => Validate();
        NewLabel.TextChanged += (_, _) => Validate();
        Validate();
    }

    private void Accept(object sender, RoutedEventArgs e) => DialogResult = true;
}
