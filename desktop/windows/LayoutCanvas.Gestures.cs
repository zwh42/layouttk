using System.Windows;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    private bool movingSelection;
    private World delta;
    internal bool GridValid { get; set; } = true;
    internal event Action<World>? TranslateRequested;

    private bool HitSelection(Point point)
    {
        if (selected?.Item.Editable != true || secondary?.Item.Editable == false ||
            DrawingTransform().Inverse is not { } inverse) return false;
        var local = inverse.Transform(point);
        var tolerance = new Pen(Highlight.Brush, 5 * scale / rendered.Scale);
        bool Hit(Shape shape) => shape.Geometry.FillContains(local) || shape.Geometry.StrokeContains(tolerance, local);
        return Hit(selected) || secondary != null && Hit(secondary);
    }

    // Resolve the gesture once at mouse-down. Moving across geometry must never convert a pan into an edit.
    internal void BeginGesture(Point point, bool extend)
    {
        down = point;
        dragStart = center;
        dragged = false;
        movingSelection = Tool == Mode.Select && !extend && HitSelection(point);
        delta = default;
    }

    internal void MoveGesture(Point point)
    {
        if (down is not Point start) return;
        Vector d = point - start;
        if (!dragged && d.Length <= 3) return;
        dragged = true;
        decimal x = (decimal)(d.X * scale), y = (decimal)(-d.Y * scale);
        if (movingSelection)
        {
            // Snap only the displacement. Preserve each shape's original grid offset.
            if (GridValid) delta = new(SnapDbu(x), SnapDbu(y));
            else DraftError?.Invoke("Enter a positive integer grid step to move the selection.");
            InvalidateVisual();
        }
        else
        {
            center = new(dragStart.X - x, dragStart.Y - y);
            Refresh();
        }
    }

    internal World? EndGesture(Point point, bool extend)
    {
        if (down == null) return null;
        MoveGesture(point);
        World? move = movingSelection && dragged && !extend && GridValid && delta != default ? delta : null;
        if (!dragged && Tool != Mode.Pan) Pick(point, extend);
        CancelGesture();
        return move;
    }

    private void CancelGesture()
    {
        down = null;
        movingSelection = dragged = false;
        delta = default;
        InvalidateVisual();
    }

    private void DrawGhost(DrawingContext dc)
    {
        if (!movingSelection || !dragged || !GridValid || selected == null) return;
        var guide = new Pen(palette.Selection.Brush, 1.8) { DashStyle = DashStyles.Dash };
        var tint = new SolidColorBrush(((SolidColorBrush)guide.Brush).Color) { Opacity = 0.22 };
        dc.PushTransform(new TranslateTransform((double)delta.X / scale, -(double)delta.Y / scale));
        dc.PushTransform(DrawingTransform());
        dc.DrawGeometry(tint, guide, selected.Geometry);
        if (secondary != null) dc.DrawGeometry(tint, guide, secondary.Geometry);
        dc.Pop();
        dc.Pop();
        var label = Text($"ΔX {delta.X}   ΔY {delta.Y} DBU", palette.Selection.Brush);
        var box = new Rect(Math.Clamp(cursor.X + 12, 0, Math.Max(0, ActualWidth - label.Width - 14)),
            Math.Clamp(cursor.Y + 12, 0, Math.Max(0, ActualHeight - label.Height - 10)),
            label.Width + 14, label.Height + 10);
        dc.DrawRoundedRectangle(Backdrop, null, box, 5, 5);
        dc.DrawText(label, box.TopLeft + new Vector(7, 5));
    }
}
