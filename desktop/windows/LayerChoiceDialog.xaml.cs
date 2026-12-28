using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;

using static Layouttk.Ui;

namespace Layouttk;

internal partial class LayerChoiceDialog : Window
{
    private sealed class Row(LayerCount count)
    {
        public LayerCount Count { get; } = count;
        public string Pair { get; } = $"{count.Number}/{count.Datatype}";
        public bool Selected { get; set; }
    }

    private readonly Row[] all;
    private Row[] matches = [];

    internal uint[][] Selection => all.Where(r => r.Selected)
        .Select(r => new uint[] { r.Count.Number, r.Count.Datatype }).ToArray();

    internal LayerChoiceDialog(string file, LayerScan scan)
    {
        all = scan.Layers.Select(count => new Row(count)).ToArray();
        InitializeComponent();
        FileLabel.Text = F($"{Path.GetFileName(file)} · Cells {scan.Cells:N0} · {scan.DbuNm:G8} nm/DBU");
        ApplyFilter();
        Loaded += (_, _) => Query.Focus();
    }

    private void FilterRows(object sender, TextChangedEventArgs e) => ApplyFilter();

    private void ApplyFilter()
    {
        var terms = Query.Text.Split([' ', ',', '，', '\t', '\r', '\n'], StringSplitOptions.RemoveEmptyEntries)
            .ToHashSet();
        matches = terms.Count == 0 ? all : all.Where(row => terms.Contains(row.Pair)
            || terms.Contains($"{row.Count.Number}") || terms.Contains($"{row.Count.Number}/")).ToArray();
        Rows.ItemsSource = matches;
        Empty.Visibility = matches.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        MatchButton.IsEnabled = matches.Length is > 0 and <= 4096;
        UpdateCount();
    }

    private void RowClicked(object sender, RoutedEventArgs e) => UpdateCount();

    private void UpdateCount()
    {
        int selected = all.Count(r => r.Selected);
        Submit.IsEnabled = selected is > 0 and <= 4096;
        Summary.Text = selected > 4096 ? T("Select up to 4,096 layers") : F($"{selected:N0} of {all.Length:N0} selected");
    }

    private void AddMatches(object sender, RoutedEventArgs e)
    {
        if (!MatchButton.IsEnabled) return;
        foreach (var row in matches) row.Selected = true;
        Rows.Items.Refresh();
        UpdateCount();
    }

    private void SearchKey(object sender, KeyEventArgs e)
    {
        if (e.Key != Key.Enter) return;
        AddMatches(sender, e);
        if (Submit.IsEnabled) Submit.Focus();
        e.Handled = true;
    }

    private void Clear(object sender, RoutedEventArgs e)
    {
        foreach (var row in all) row.Selected = false;
        Rows.Items.Refresh();
        UpdateCount();
    }

    private void Accept(object sender, RoutedEventArgs e)
    {
        if (Submit.IsEnabled) DialogResult = true;
    }

    internal void Smoke(string query, int count)
    {
        if (Submit.IsEnabled) throw new InvalidDataException("Started with hidden selection.");
        Query.Text = query;
        AddMatches(this, new RoutedEventArgs());
        Query.Text = "404/404";
        if (matches.Length != 0 || MatchButton.IsEnabled || Selection.Length != count || !Submit.IsEnabled)
            throw new InvalidDataException("Filtering changed the checked layers.");
        Clear(this, new RoutedEventArgs());
        Query.Text = query;
        AddMatches(this, new RoutedEventArgs());
        if (Selection.Length != count) throw new InvalidDataException("Failed to reselect layers.");
    }
}
