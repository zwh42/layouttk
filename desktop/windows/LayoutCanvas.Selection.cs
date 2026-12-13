using System.Windows;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    private const int SelectionLimit = 4096;
    // Ordered for A − B. Inspection can contain one noneditable item, never a mixed group.
    private readonly List<Shape> selection = [];
    internal bool HasCurrentFrame => lastFrame != null && rendered == Current;
    internal Item[] Selection => selection.Select(shape => shape.Item).ToArray();
    internal Item? Secondary => selection.Count > 1 ? selection[1].Item : null;

    private void SelectionUpdated()
    {
        if (handles != null && !MatchesSelection(handles.Cell, handles.Element)) ClearHandles();
        SelectionChanged?.Invoke(selection.FirstOrDefault()?.Item);
        InvalidateVisual();
    }

    private void RestoreSelection()
    {
        if (selection.Count == 0) return;
        // Rebind direct shapes by record number. Their rendered outlines can change with zoom.
        // A nested inspection also needs an instance path and a repetition anchor.
        var prior = selection[0].Item;
        if (!prior.Editable)
        {
            var inspected = shapes.FirstOrDefault(s => !s.Item.Editable && s.Item.Kind == prior.Kind &&
                s.Item.Cell == prior.Cell && s.Item.Path == prior.Path &&
                s.Item.Element == prior.Element && s.Item.Points[0].SequenceEqual(prior.Points[0]));
            selection.Clear();
            if (inspected != null) selection.Add(inspected);
        }
        else
        {
            var wanted = selection.Select(s => s.Item.Element).ToHashSet();
            var visible = new Dictionary<int, Shape>();
            foreach (var shape in shapes)
                if (shape.Item.Editable && shape.Item.Cell == prior.Cell && wanted.Contains(shape.Item.Element))
                    visible[shape.Item.Element] = shape;
            if (movingSelection && visible.Count != selection.Count) CancelGesture();
            selection.RemoveAll(s => !visible.ContainsKey(s.Item.Element));
            for (int i = 0; i < selection.Count; i++) selection[i] = visible[selection[i].Item.Element];
        }
        SelectionUpdated();
    }

    private Func<Shape, bool> HitTestAt(Point point)
    {
        if (DrawingTransform().Inverse is not { } inverse) return _ => false;
        var local = inverse.Transform(point);
        var tolerance = new Pen(Highlight.Brush, 5 * scale / rendered.Scale);
        return s => s.Geometry.FillContains(local) || s.Geometry.StrokeContains(tolerance, local);
    }

    private void SelectAt(Point point, bool extend)
    {
        var hit = HitTestAt(point);
        if (!extend)
        {
            selection.Clear();
            if (shapes.LastOrDefault(hit) is Shape picked) selection.Add(picked);
        }
        else if (selection.Count == 0 || !selection[0].Item.Editable)
        {
            // Shift can reach direct geometry underneath a label or instance.
            var picked = shapes.LastOrDefault(s => s.Item.Editable && hit(s));
            if (picked == null) return;
            selection.Clear();
            selection.Add(picked);
        }
        else
        {
            // Prefer an unselected shape underneath A. When all hits are selected,
            // remove the most recently added hit so repeated Shift+click undoes the addition.
            var chosen = selection.Select(s => s.Item.Element).ToHashSet();
            var next = shapes.LastOrDefault(s => s.Item.Editable && !chosen.Contains(s.Item.Element) && hit(s));
            if (next != null)
            {
                if (selection.Count >= SelectionLimit) { WarnLimit(); return; }
                selection.Add(next);
            }
            else
            {
                int index = selection.FindLastIndex(s => hit(s));
                if (index < 0) return;
                selection.RemoveAt(index);
            }
        }
        SelectionUpdated();
    }

    private void WarnLimit() =>
        DraftError?.Invoke("Select at most 4,096 shapes. The previous selection is unchanged.");

    internal void SelectBox(Point start, Point end, bool extend)
    {
        var view = Current;
        if (lastFrame == null || rendered != view)
        {
            DraftError?.Invoke("Wait for the current view to finish drawing, then select again.");
            return;
        }
        if (lastFrame.Truncated)
        {
            DraftError?.Invoke("The view is truncated. Zoom in before using Marquee.");
            return;
        }
        var box = new Rect(start, end);
        box.Intersect(new Rect(RenderSize));
        bool append = extend && selection.Count > 0 && selection[0].Item.Editable;
        HashSet<int> seen = append ? selection.Select(s => s.Item.Element).ToHashSet() : [];
        var added = new List<Shape>();
        foreach (var shape in shapes)
        {
            var item = shape.Item;
            if (!item.Editable || item.LocalBounds is not [var x0, var y0, var x1, var y1]) continue;
            // Both corners of the original local bounds must be enclosed.
            if (!box.Contains(view.Screen(new(x0, y0))) || !box.Contains(view.Screen(new(x1, y1)))) continue;
            if (!seen.Add(item.Element)) continue;
            if (seen.Count > SelectionLimit) { WarnLimit(); return; }
            added.Add(shape);
        }
        if (!append) selection.Clear();
        selection.AddRange(added.OrderBy(shape => shape.Item.Element));
        SelectionUpdated();
    }

    private void DrawMarquee(DrawingContext dc)
    {
        if (Tool != Mode.Marquee || !dragged || down is not Point start) return;
        var box = new Rect(start, cursor);
        var outline = new Pen(palette.Selection.Brush, 1.5) { DashStyle = DashStyles.Dash };
        var tint = new SolidColorBrush(((SolidColorBrush)outline.Brush).Color) { Opacity = 0.1 };
        dc.DrawRectangle(tint, outline, box);
        var a = Current.At(start);
        var b = Current.At(cursor);
        var label = Text($"{Math.Abs(b.X - a.X):0} × {Math.Abs(b.Y - a.Y):0} DBU", palette.Selection.Brush);
        var caption = new Rect(Math.Clamp(box.Left, 0, Math.Max(0, ActualWidth - label.Width - 12)),
            Math.Clamp(box.Top - label.Height - 8, 0, Math.Max(0, ActualHeight - label.Height - 6)),
            label.Width + 12, label.Height + 6);
        dc.DrawRoundedRectangle(Backdrop, null, caption, 4, 4);
        dc.DrawText(label, caption.TopLeft + new Vector(6, 3));
    }
}
