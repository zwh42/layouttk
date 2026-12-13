using System.Windows;
using System.Windows.Controls;

namespace Layouttk;

public partial class MainWindow
{
    private HashSet<(uint, uint)>? savedMask;

    private void FindCell(object sender, RoutedEventArgs e)
    {
        CellSearch.Focus();
        CellSearch.SelectAll();
    }

    private void FindLayer(object sender, RoutedEventArgs e)
    {
        LayerSearch.Focus();
        LayerSearch.SelectAll();
    }

    private void FilterCells(object sender, TextChangedEventArgs e)
    {
        string query = CellSearch.Text.Trim();
        bool search = query.Length > 0;
        CellHint.Visibility = Cells.Visibility = search ? Visibility.Collapsed : Visibility.Visible;
        CellMatches.Visibility = search ? Visibility.Visible : Visibility.Collapsed;
        var names = search ? cells.Keys.Where(name => name.Contains(query, StringComparison.OrdinalIgnoreCase))
            .Order(StringComparer.OrdinalIgnoreCase).ToArray() : [];
        CellMatches.ItemsSource = names;
        CellCount.Text = search ? $"{names.Length:N0} / {cells.Count:N0}" : $"{cells.Count:N0}";
    }

    private void ChooseCell(object sender, SelectionChangedEventArgs e)
    {
        if (CellMatches.SelectedItem is not string name || !cells.TryGetValue(name, out var target)) return;
        if (target != active) SelectCell(target);
        SelectNode(name);
    }

    private void SelectNode(string name)
    {
        // Keep the tree in sync so clearing the search returns to this definition.
        if (!parent.ContainsKey(name)) return;
        var route = new Stack<string>();
        for (string? key = name; key != null; key = parent[key]) route.Push(key);
        var items = Cells.Items;
        while (route.TryPop(out var key))
        {
            var node = items.Cast<TreeViewItem>().First(n => (string)n.Tag == key);
            if (route.Count == 0) { node.IsSelected = true; node.BringIntoView(); break; }
            Expand(node);
            node.IsExpanded = true;
            items = node.Items;
        }
    }

    private void FilterLayers(object sender, TextChangedEventArgs e) => ShowLayerResults();

    private void ShowLayerResults()
    {
        var query = LayerSearch.Text.Trim();
        LayerHint.Visibility = query.Length == 0 ? Visibility.Visible : Visibility.Collapsed;
        Layers.ItemsSource = query.Length == 0 ? layers : layers.Where(row =>
            row.Label.Contains(query, StringComparison.OrdinalIgnoreCase)).ToArray();
    }

    private void IsolateLayer(object sender, RoutedEventArgs e)
    {
        if (sender is not Button { DataContext: LayerRow row }) return;
        savedMask ??= layers.Where(l => !l.Shown).Select(l => (l.Pair[0], l.Pair[1])).ToHashSet();
        foreach (var layer in layers) layer.Shown = layer == row;
        RestoreMask.Visibility = Visibility.Visible;
        SetLayer(row.Pair);
        Layers.Items.Refresh();
        LayerChanged(sender, e);
    }

    private void RestoreLayers(object sender, RoutedEventArgs e)
    {
        if (savedMask == null) return;
        foreach (var row in layers) row.Shown = !savedMask.Contains((row.Pair[0], row.Pair[1]));
        savedMask = null;
        RestoreMask.Visibility = Visibility.Collapsed;
        Layers.Items.Refresh();
        LayerChanged(sender, e);
    }
}
